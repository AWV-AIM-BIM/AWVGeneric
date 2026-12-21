"""
Sharepoint Client for Microsoft Graph API Integration

This module provides a client for interacting with Microsoft SharePoint through the Graph API.
It handles authentication using MSAL (Microsoft Authentication Library) with client credentials flow
and provides methods for common SharePoint operations like listing files and folders.

Notes:
- Uses OAuth 2.0 client credentials flow (app-only authentication)
- Requires MSAL and requests libraries
- Designed for Azure AD registered applications with site access
"""

import argparse
import logging
import json
import time
from pathlib import Path
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor, as_completed

import msal
import requests
from requests.exceptions import RequestException

from API.auth.settings import load_settings
from API.constants.http import (
    HTTP_OK,
    HTTP_CREATED,
    HTTP_NO_CONTENT,
    HTTP_NOT_FOUND,
    HTTP_REQUEST_TIMEOUT,
    HTTP_TOO_MANY_REQUESTS,
    HTTP_SERVER_ERROR_MIN,
    HTTP_SERVER_ERROR_MAX,
)
from API.constants.ascii import ASCII_CONTROL_MAX, ASCII_DEL

logger = logging.getLogger(__name__)


def _all_credentials_provided(
    client_id: str | None,
    tenant_id: str | None,
    site_url: str | None,
    client_secret: str | None,
) -> bool:
    return all(v is not None for v in (client_id, tenant_id, site_url)) and client_secret is not None


def _load_settings_from_file(
    client_id: str | None,
    tenant_id: str | None,
    site_url: str | None,
    client_secret: str | None,
) -> tuple[str | None, str | None, str | None, str | None]:
    settings = load_settings("settings_sharepoint.json")
    client_id = client_id or settings.get("client_id")
    tenant_id = tenant_id or settings.get("tenant_id")
    site_url = site_url or settings.get("site_url")
    client_secret = client_secret or settings.get("secret") or settings.get("client_secret")
    return client_id, tenant_id, site_url, client_secret


logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")

MAX_SIMPLE_UPLOAD_SIZE = 250 * 1024 * 1024
UPLOAD_SESSION_CHUNK_SIZE = 10 * 1024 * 1024
MAX_DELETE_RETRIES = 3


MSG_CLIENT_SECRET_REQUIRED = "client_secret is required for client credentials flow"

MSG_SITE_URL_REQUIRED = "site_url is required for SharepointClient operations"

MSG_TENANT_ID_REQUIRED = "tenant_id is required for SharepointClient operations"

MSG_TOKEN_FOUT = "Token fout: %s"

MSG_SITE_FOUT = "Fout bij ophalen site: %s - %s"

MSG_CREATE_FOLDER_FAILED = "Failed to create folder '%s': %s - %s"

MSG_FOLDER_PATH_EMPTY = "folder_path must not be empty"

MSG_DEFAULT_LIB_FAILED = "Failed to get default document library: %s - %s"

MSG_RESOLVE_FOLDER_FAILED = "Failed to resolve remote folder path"

MSG_LIST_CHILDREN_FAILED = "Failed to list children: %s - %s"

MSG_DOWNLOAD_FAILED = "Failed to download file %s: %s - %s"

MSG_GET_ITEM_FAILED = "Failed to get item %s: %s - %s"

MSG_DELETE_ITEM_FAILED = "Failed to delete item %s: %s - %s"

MSG_LOCAL_FILE_NOT_FOUND = "Local file not found: %s"

MSG_ILLEGAL_FILENAME_CHARS = "Illegal character(s) in filename: %r"

MSG_UPLOAD_FAILED = "Failed to upload %s: %s - %s"

MSG_LOCAL_FOLDER_NOT_FOUND = "Local folder not found: %s"

MSG_CREATE_UPLOAD_SESSION_FAILED = "Failed to create upload session for %s: %s - %s"

MSG_UPLOAD_CHUNK_FAILED = "Failed to upload chunk: %s - %s"

MSG_COMPLETE_UPLOAD_FAILED = "Failed to complete upload: %s - %s"

MSG_UPLOAD_INCOMPLETE = "Upload incomplete"

MSG_NO_VALID_TOKEN = "Geen geldige token beschikbaar. Eerst inloggen met first_login()."


@dataclass
class SharepointCredentials:
    client_id: str | None = None
    tenant_id: str | None = None
    site_url: str | None = None
    client_secret: str | None = None


class SharepointClient:
    """
    Client for interacting with Microsoft SharePoint via the Graph API.

    This client handles authentication via MSAL client credentials flow and provides
    methods for listing files and folders in a SharePoint site.

    Attributes:
        client_id (str): Azure AD application client ID
        tenant_id (str): Azure AD tenant ID
        client_secret (str): Azure AD application client secret
        site_url (str): SharePoint site URL
        scopes (list): OAuth scopes required for SharePoint access
        app (ConfidentialClientApplication): MSAL application instance
    """

    def _load_settings_fallback(
        self,
        client_id: str | None,
        tenant_id: str | None,
        site_url: str | None,
        client_secret: str | None,
    ) -> tuple[str | None, str | None, str | None, str | None]:
        if _all_credentials_provided(client_id, tenant_id, site_url, client_secret):
            return client_id, tenant_id, site_url, client_secret

        return _load_settings_from_file(client_id, tenant_id, site_url, client_secret)

    def _init_msal_app(self, client_id: str, authority: str, client_secret: str | None, use_client_credentials: bool):
        if use_client_credentials:
            if not client_secret:
                raise ValueError(MSG_CLIENT_SECRET_REQUIRED)
            return msal.ConfidentialClientApplication(
                client_id,
                authority=authority,
                client_credential=client_secret,
            )
        return msal.PublicClientApplication(
            client_id,
            authority=authority,
        )

    def _parse_site_urls(self, site_url: str):
        parts = site_url.split("/sites/")
        if len(parts) <= 1:
            return site_url, None
        path_parts = parts[1].split("/")
        if len(path_parts) > 1:
            return f"{parts[0]}/sites/{path_parts[0]}", parts[1]
        return site_url, None

    def __init__(
        self,
        credentials: SharepointCredentials | None = None,
        scopes: list | None = None,
        token_file: Path | None = None,
        use_client_credentials: bool = True,
        **kwargs,
    ):
        """
        Initialize the SharePoint client.
        """
        if credentials is None:
            credentials = SharepointCredentials(
                client_id=kwargs.pop("client_id", None),
                tenant_id=kwargs.pop("tenant_id", None),
                site_url=kwargs.pop("site_url", None),
                client_secret=kwargs.pop("client_secret", None),
            )
        client_id, tenant_id, site_url, client_secret = self._load_settings_fallback(
            credentials.client_id, credentials.tenant_id, credentials.site_url, credentials.client_secret
        )

        if not site_url:
            raise ValueError(MSG_SITE_URL_REQUIRED)

        self.client_id = client_id
        self.tenant_id = tenant_id
        self.client_secret = client_secret
        self.site_url = site_url.rstrip("/")
        self.scopes = scopes or ["https://graph.microsoft.com/.default"]
        self.token_file = Path(token_file) if token_file else None
        self.use_client_credentials = use_client_credentials

        if not self.tenant_id:
            raise ValueError(MSG_TENANT_ID_REQUIRED)
        if not self.client_id:
            raise ValueError("client_id is required")  # noqa: TRY003
        authority = f"https://login.microsoftonline.com/{self.tenant_id}"

        self.app = self._init_msal_app(self.client_id, authority, self.client_secret, use_client_credentials)
        self.parent_site_url, self.subsite_path = self._parse_site_urls(self.site_url)
        self._session = requests.Session()
        self._download_chunk_size = 4 * 1024 * 1024
        self._max_download_workers = 8
        self._access_token = None
        self._token_expires_at = 0

    def close(self) -> None:
        """Close the underlying HTTP session."""
        if self._session:
            self._session.close()

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc_val, _exc_tb):
        self.close()
        return False

    def __del__(self):
        self.close()

    def get_access_token(self) -> str:
        """Get an access token using client credentials flow with caching."""
        now = time.time()
        if self._access_token and now < self._token_expires_at - 60:
            return self._access_token

        result = self.app.acquire_token_for_client(scopes=self.scopes)
        if "access_token" not in result:
            raise RuntimeError(MSG_TOKEN_FOUT % result.get("error_description"))
        self._access_token = result["access_token"]
        expires_in = result.get("expires_in", 3600)
        self._token_expires_at = now + expires_in
        return self._access_token

    def _get_headers(self) -> dict:
        """Get headers with authorization token."""
        return {
            "Authorization": f"Bearer {self.get_access_token()}",
            "Content-Type": "application/json",
        }

    def _get_site_id(self) -> str:
        """
        Get the site ID from the parent site URL.

        The Graph API expects the site path in the format:
        hostname:/sites/path
        """
        headers = self._get_headers()
        site_path = self.parent_site_url.split("https://")[-1]
        # Convert to colon format: hostname:/sites/path
        colon_format = site_path.replace("/sites/", ":/sites/")
        url = f"https://graph.microsoft.com/v1.0/sites/{colon_format}"
        resp = self._session.get(url, headers=headers)
        if resp.status_code != HTTP_OK:
            raise RuntimeError(MSG_SITE_FOUT % (resp.status_code, resp.text))
        return resp.json()["id"]

    def list_document_libraries(self):
        """List all document libraries in the SharePoint site."""
        site_id = self._get_site_id()
        headers = self._get_headers()
        url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives"
        resp = self._session.get(url, headers=headers)

        if resp.status_code == HTTP_OK:
            items = resp.json().get("value", [])
            for item in items:
                pass
        else:
            pass

    def list_library_items(self, document_library_id: str):
        """List files/folders in a specific document library."""
        items = list(self._list_children("root", document_library_id))
        for item in items:
            soort = "Map" if "folder" in item else "Bestand"

    def list_root_items(self, document_library_id: str | None = None):
        """
        List files/folders in the root of the SharePoint site.

        Args:
            document_library_id: Optional document library ID. If not provided, lists items from all document libraries.
        """
        if document_library_id:
            items = list(self._list_children("root", document_library_id))
            for item in items:
                soort = "Map" if "folder" in item else "Bestand"
        else:
            # List all document libraries and their contents
            site_id = self._get_site_id()
            headers = self._get_headers()
            url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives"
            resp = self._session.get(url, headers=headers)
            if resp.status_code == HTTP_OK:
                libraries = resp.json().get("value", [])
                for library in libraries:
                    library_name = library.get("name", "(default)")
                    library_id = library.get("id")
                    items = list(self._list_children("root", library_id))
                    for item in items:
                        soort = "Map" if "folder" in item else "Bestand"
            else:
                pass

    def get_document_library_by_name(self, library_name: str) -> dict | None:
        """
        Get a document library by name from the SharePoint site.

        Args:
            library_name: Name of the document library to find

        Returns:
            Document library object if found, None otherwise
        """
        site_id = self._get_site_id()
        headers = self._get_headers()
        url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drives"
        resp = self._session.get(url, headers=headers)

        if resp.status_code == HTTP_OK:
            items = resp.json().get("value", [])
            for item in items:
                if item.get("name") == library_name:
                    return item
        return None

    # ---------- Folder Resolution & Creation ----------

    def _get_or_create_folder(
        self,
        parent_id: str,
        folder_name: str,
        document_library_id: str | None = None,
    ) -> dict:
        """
        Find an existing folder by name under a parent, or create it if missing.

        Args:
            parent_id: The parent folder/item ID (or 'root' for document library root)
            folder_name: Name of the folder to find or create
            document_library_id: Document library ID. If not provided, uses the default document library.

        Returns:
            Folder item dict with 'id', 'name', 'folder' properties.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        headers = self._get_headers()

        # First, try to find existing folder
        if parent_id == "root":
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root/children"
        else:
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{parent_id}/children"
        resp = self._session.get(url, headers=headers)

        if resp.status_code == HTTP_OK:
            items = resp.json().get("value", [])
            for item in items:
                if item.get("name") == folder_name and "folder" in item:
                    return item

        # Not found, create it
        if parent_id == "root":
            create_url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root/children"
        else:
            create_url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{parent_id}/children"

        create_payload = {
            "name": folder_name,
            "folder": {},
            "@microsoft.graph.conflictBehavior": "rename",
        }
        resp = self._session.post(create_url, headers=headers, json=create_payload)
        if resp.status_code in {HTTP_OK, HTTP_CREATED}:
            return resp.json()
        else:
            raise RuntimeError(MSG_CREATE_FOLDER_FAILED % (folder_name, resp.status_code, resp.text))

    def _get_or_create_folder_path(
        self,
        folder_path: str,
        document_library_id: str | None = None,
    ) -> dict | None:
        """
        Resolve a nested folder path, creating missing parent folders.

        Given a path like 'RSA/RSA_OneDrive', walk segments and create each
        missing parent folder, returning the final folder identifier.

        Args:
            folder_path: Relative path like 'FolderA/FolderB/FolderC'
            document_library_id: Document library ID. If not provided, uses the default.

        Returns:
            Final folder item dict.
        """
        segments = [seg for seg in folder_path.strip("/").split("/") if seg]
        if not segments:
            raise ValueError(MSG_FOLDER_PATH_EMPTY)

        current_parent = "root"
        final_folder = None

        for segment in segments:
            final_folder = self._get_or_create_folder(current_parent, segment, document_library_id)
            current_parent = final_folder["id"]

        return final_folder

    def _get_default_document_library_id(self) -> str:
        """Get the default document library ID for the site."""
        site_id = self._get_site_id()
        headers = self._get_headers()
        url = f"https://graph.microsoft.com/v1.0/sites/{site_id}/drive"
        resp = self._session.get(url, headers=headers)
        if resp.status_code == HTTP_OK:
            return resp.json()["id"]
        raise RuntimeError(MSG_DEFAULT_LIB_FAILED % (resp.status_code, resp.text))

    # ---------- Listing & Lookup ----------

    def _list_children(
        self,
        parent_id: str,
        document_library_id: str | None = None,
        page_size: int = 200,
    ):
        """
        Enumerate all immediate child items (folders and files) within a given
        parent folder, with pagination.

        Args:
            parent_id: The parent folder/item ID (or 'root' for document library root)
            document_library_id: Document library ID. If not provided, uses the default.
            page_size: Number of items per page (max 999 per Graph API).

        Yields:
            Item dicts for each child (folder or file).
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        headers = self._get_headers()

        if parent_id == "root":
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root/children"
        else:
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{parent_id}/children"

        # Add page size parameter
        params = {"$top": page_size}

        while url:
            resp = self._session.get(url, headers=headers, params=params)
            params = None  # Only use $top on first request; subsequent pages use @odata.nextLink
            if resp.status_code != HTTP_OK:
                raise RuntimeError(MSG_LIST_CHILDREN_FAILED % (resp.status_code, resp.text))

            data = resp.json()
            for item in data.get("value", []):
                yield item

            url = data.get("@odata.nextLink")

    def _find_child_by_name(
        self,
        parent_id: str,
        name: str,
        document_library_id: str | None = None,
    ) -> dict | None:
        """
        Locate a single child item (file or folder) by name within a parent folder.

        Args:
            parent_id: The parent folder/item ID (or 'root' for document library root)
            name: Name of the child item to find
            document_library_id: Document library ID. If not provided, uses the default.

        Returns:
            Item dict if found, None otherwise.
        """
        for item in self._list_children(parent_id, document_library_id):
            if item.get("name") == name:
                return item
        return None

    # ---------- Temporary File & Skip Filters ----------

    def _is_temporary_workbook(self, filename: str) -> bool:
        """
        Return True for temporary/lock workbook filenames.

        Matches: '_tmp_' suffix, '~$' lock prefix, '.lock' suffix.
        """
        return "_tmp_" in filename or filename.startswith("~$") or filename.endswith(".lock")

    def _should_skip(self, name: str) -> bool:
        """
        Return True for folder/file names that should never be mirrored.
        """
        return name.lower() in {"archief", "archivedreports", "staged_summaries", "logs"}

    def _is_safe_name(self, name: str) -> bool:
        """
        Validate a safe component name for local filesystem.

        Rejects: empty, '.', '..', names containing '/' or '\\', control characters.
        """
        if not name or name in (".", ".."):
            return False
        if "/" in name or "\\" in name:
            return False
        if any(ord(c) < ASCII_CONTROL_MAX or ord(c) == ASCII_DEL for c in name):
            return False
        return True

    def _is_expected_root_folder_name(self, name: str) -> bool:
        """
        Return True for expected root-level folder names.

        Matches 'overzicht' (case-insensitive) or bucket pattern 'NNNN-NNNN'.
        """
        import re

        return name.lower() == "overzicht" or bool(re.match(r"^\d{4}-\d{4}$", name))

    # ---------- Retry & Error Handling ----------

    def _is_http_retryable(self, resp) -> bool:
        try:
            status = resp.status_code
            if (
                status in {HTTP_REQUEST_TIMEOUT, HTTP_TOO_MANY_REQUESTS}
                or HTTP_SERVER_ERROR_MIN <= status < HTTP_SERVER_ERROR_MAX
            ):
                return True
            text = resp.text.lower()
            if any(kw in text for kw in ("rate limit", "quota", "throttle", "too many requests")):
                return True
        except (AttributeError, UnicodeDecodeError):  # fmt: skip
            pass
        return False

    def _is_retryable_library_error(self, exc: Exception) -> bool:
        """
        Classify an exception as transient/retryable.
        """
        import requests.exceptions as req_exc

        if isinstance(exc, (req_exc.Timeout, req_exc.ConnectionError)):
            return True

        if isinstance(exc, req_exc.HTTPError):
            resp = getattr(exc, "response", None)
            if resp is not None and self._is_http_retryable(resp):
                return True

        msg = str(exc).lower()
        if any(kw in msg for kw in ("rate limit", "quota", "throttle", "too many requests")):
            return True

        return False

    def _retry_on_library_error(self, func, *args, **kwargs):
        """
        Retry a wrapped API call with exponential backoff.

        Base delay 2s, max delay 120s, max retries 5.
        """
        import time

        base_delay = 2
        max_delay = 120
        max_retries = 5

        for attempt in range(max_retries + 1):
            try:
                return func(*args, **kwargs)
            except (RequestException, OSError) as exc:
                if attempt == max_retries or not self._is_retryable_library_error(exc):
                    raise
                delay = min(base_delay, max_delay)
                logger.warning(
                    "Retryable error (attempt %s/%s): %s. Waiting %.1fs...",
                    attempt + 1,
                    max_retries,
                    exc,
                    delay,
                )
                time.sleep(delay)

    # ---------- Download (SharePoint → Local Mirror) ----------

    def _clear_local_mirror_target(self, local_folder: Path) -> None:
        """
        Remove all contents of a local folder before downloading,
        while preserving local-only control folders.
        """
        if not local_folder.exists():
            local_folder.mkdir(parents=True, exist_ok=True)
            return

        preserved = {"archief", "archivedreports", "staged_summaries", "logs"}
        for item in local_folder.iterdir():
            if item.name.lower() in preserved:
                continue
            if item.is_dir():
                import shutil

                shutil.rmtree(item)
            else:
                item.unlink()

    def _download_file(
        self,
        item_id: str,
        local_path: Path,
        document_library_id: str | None = None,
        chunk_size: int | None = None,
    ) -> None:
        """
        Download a single file by its item-id into a local path,
        with resumable/streaming capability.

        Args:
            item_id: Graph item ID of the file
            local_path: Local file path to save to
            document_library_id: Document library ID. If not provided, uses the default.
            chunk_size: Streaming chunk size in bytes (defaults to self._download_chunk_size)
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        if chunk_size is None:
            chunk_size = self._download_chunk_size

        headers = self._get_headers()
        url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{item_id}/content"
        start_time = time.time()

        def _do_download():
            resp = self._session.get(url, headers=headers, stream=True)
            if resp.status_code != HTTP_OK:
                raise RuntimeError(MSG_DOWNLOAD_FAILED % (item_id, resp.status_code, resp.text))
            local_path.parent.mkdir(parents=True, exist_ok=True)
            bytes_written = 0
            with local_path.open("wb") as f:
                for chunk in resp.iter_content(chunk_size=chunk_size):
                    if chunk:
                        f.write(chunk)
                        bytes_written += len(chunk)
            elapsed = time.time() - start_time
            rate_mbps = (bytes_written / 1024 / 1024) / elapsed if elapsed > 0 else 0
            logger.info(
                "Downloaded: %s (%s bytes, %.2fs, %.2f MB/s)",
                local_path,
                f"{bytes_written:,}",
                elapsed,
                rate_mbps,
            )

        self._retry_on_library_error(_do_download)

    def _should_skip_remote_item(self, name: str, is_root: bool, apply_root_filter: bool) -> bool:
        return (
            not name
            or self._is_temporary_workbook(name)
            or not self._is_safe_name(name)
            or (is_root and apply_root_filter and not self._is_expected_root_folder_name(name))
            or self._should_skip(name)
        )

    def _download_tree(
        self,
        parent_id: str,
        local_folder: Path,
        document_library_id: str | None = None,
        is_root: bool = True,
        apply_root_filter: bool = False,
    ) -> None:
        """
        Recursively download a folder tree and mirror all files into a local directory.
        Uses parallel downloads for files (controlled by self._max_download_workers).
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        items = list(self._list_children(parent_id, document_library_id))

        files_to_download = []
        for item in items:
            name = item.get("name", "")
            if self._should_skip_remote_item(name, is_root, apply_root_filter):
                continue

            local_item_path = local_folder / name

            if "folder" in item:
                local_item_path.mkdir(parents=True, exist_ok=True)
                self._download_tree(
                    item["id"], local_item_path, document_library_id, is_root=False, apply_root_filter=apply_root_filter
                )
            elif "file" in item:
                files_to_download.append((item["id"], local_item_path))

        if files_to_download:
            logger.info(
                "Starting parallel download of %s files with %s workers",
                len(files_to_download),
                self._max_download_workers,
            )
            start_time = time.time()
            with ThreadPoolExecutor(max_workers=self._max_download_workers) as executor:
                futures = {
                    executor.submit(self._download_file, item_id, local_path, document_library_id): local_path
                    for item_id, local_path in files_to_download
                }
                for future in as_completed(futures):
                    local_path = futures[future]
                    try:
                        future.result()
                    except (RequestException, OSError, RuntimeError) as exc:
                        logger.error("Failed to download %s: %s", local_path, exc)
                        raise exc
            elapsed = time.time() - start_time
            logger.info(
                "Completed parallel download of %s files in %.2fs",
                len(files_to_download),
                elapsed,
            )

    def sync_library_to_local(
        self,
        remote_folder_path: str,
        local_folder: str | Path,
        document_library_id: str | None = None,
    ) -> bool:
        """
        Public download mirror: resolve/ensure a remote folder path,
        clear the local mirror target, download the full tree,
        return success/failure.

        Args:
            remote_folder_path: Remote folder path like 'RSA/RSA_OneDrive'.
                               Empty string means the entire document library root.
            local_folder: Local directory to mirror into
            document_library_id: Document library ID. If not provided, uses the default.

        Returns:
            True on success, False on failure.
        """
        try:
            local_path = Path(local_folder)
            self._clear_local_mirror_target(local_path)

            # Resolve/create the remote folder path
            if remote_folder_path and remote_folder_path.strip("/"):
                remote_folder = self._get_or_create_folder_path(remote_folder_path, document_library_id)
                if remote_folder is None:
                    raise RuntimeError(MSG_RESOLVE_FOLDER_FAILED)
                parent_id = remote_folder["id"]
            else:
                # Empty path = entire document library root
                parent_id = "root"

            # Download the tree
            apply_root_filter = bool(remote_folder_path and remote_folder_path.strip("/"))
            self._download_tree(parent_id, local_path, document_library_id, apply_root_filter=apply_root_filter)
        except (RequestException, OSError) as exc:
            logger.error("sync_library_to_local failed: %s", exc)
            return False
        else:
            return True

    # ---------- Deletion ----------

    def _delete_library_item_recursive(
        self, item_id: str, document_library_id: str | None = None, item_name: str | None = None
    ) -> None:
        """
        Delete an item and, if it is a folder, delete all its contents first.

        Args:
            item_id: Graph item ID to delete
            document_library_id: Document library ID. If not provided, uses the default.
            item_name: Optional name of the item for logging purposes.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        headers = self._get_headers()
        url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{item_id}"

        def _do_delete():
            # First get the item to check if it's a folder
            resp = self._session.get(url, headers=headers)
            if resp.status_code == HTTP_NOT_FOUND:
                # Item already deleted - treat as success
                log_name = item_name or item_id
                logger.info("Item already deleted (404): %s", log_name)
                return
            if resp.status_code != HTTP_OK:
                raise RuntimeError(MSG_GET_ITEM_FAILED % (item_id, resp.status_code, resp.text))
            item = resp.json()

            # If it's a folder, recursively delete children first
            if "folder" in item:
                children_url = f"{url}/children"
                children_resp = self._session.get(children_url, headers=headers)
                if children_resp.status_code == HTTP_OK:
                    for child in children_resp.json().get("value", []):
                        child_name = child.get("name", child["id"])
                        self._delete_library_item_recursive(child["id"], document_library_id, child_name)

            # Delete the item itself
            del_resp = self._session.delete(url, headers=headers)
            if del_resp.status_code not in {HTTP_OK, HTTP_NO_CONTENT}:
                raise RuntimeError(MSG_DELETE_ITEM_FAILED % (item_id, del_resp.status_code, del_resp.text))
            log_name = item_name or item.get("name", item_id)
            logger.info("Deleted: %s", log_name)

        self._retry_on_library_error(_do_delete)

    def clear_folder_contents(
        self,
        folder_id: str,
        document_library_id: str | None = None,
    ) -> None:
        """
        Delete all contents of a folder while keeping the folder itself.

        Args:
            folder_id: The folder item ID (or 'root' for document library root)
            document_library_id: Document library ID. If not provided, uses the default.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        headers = self._get_headers()

        def _do_clear():
            if folder_id == "root":
                url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root/children"
            else:
                url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{folder_id}/children"

            resp = self._session.get(url, headers=headers)
            if resp.status_code != HTTP_OK:
                raise RuntimeError(MSG_LIST_CHILDREN_FAILED % (resp.status_code, resp.text))

            items = resp.json().get("value", [])
            for item in items:
                item_name = item.get("name", item["id"])
                self._delete_library_item_recursive(item["id"], document_library_id, item_name)

        self._retry_on_library_error(_do_clear)

    # ---------- Upload (Local Mirror → SharePoint) ----------

    def _upload_or_update_file_once(
        self,
        local_path: Path,
        parent_id: str,
        document_library_id: str | None = None,
    ) -> dict:
        """
        Create a new file or update an existing one in a target folder,
        replacing a conflicting folder with file deletion when names collide.

        Args:
            local_path: Local file path to upload
            parent_id: Remote parent folder ID (or 'root')
            document_library_id: Document library ID. If not provided, uses the default.

        Returns:
            The uploaded/updated item dict.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        if not local_path.exists():
            raise FileNotFoundError(MSG_LOCAL_FILE_NOT_FOUND % local_path)

        filename = local_path.name

        # SharePoint/Windows do not allow certain characters in file names
        illegal_chars = set('<>:"/\\|?*')
        bad = [c for c in filename if c in illegal_chars]
        if bad:
            logger.error("Illegal character(s) in filename %r: %s", filename, "".join(sorted(set(bad))))
            raise ValueError(MSG_ILLEGAL_FILENAME_CHARS % filename)
        headers = self._get_headers()

        # Check for existing item with same name
        existing = self._find_child_by_name(parent_id, filename, document_library_id)

        # If there's a folder with the same name, delete it first
        if existing and "folder" in existing:
            logger.info("Removing conflicting folder: %s", filename)
            self._delete_library_item_recursive(existing["id"], document_library_id, filename)
            existing = None

        file_size = local_path.stat().st_size
        use_upload_session = file_size > MAX_SIMPLE_UPLOAD_SIZE

        if use_upload_session:
            logger.info("File %s is %s bytes, using upload session", filename, file_size)
            existing_file_id = existing["id"] if existing and "file" in existing else None
            upload_url = self._create_upload_session(parent_id, filename, document_library_id, existing_file_id)
            return self._upload_large_file(local_path, upload_url)

        if existing and "file" in existing:
            # Update existing file
            upload_url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{existing['id']}/content"
            method = "PUT"
        else:
            # Create new file
            if parent_id == "root":
                upload_url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root:/{filename}:/content"
            else:
                upload_url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{parent_id}:/{filename}:/content"
            method = "PUT"

        headers["Content-Type"] = "application/octet-stream"

        def _do_upload():
            with local_path.open("rb") as f:
                if (
                    method == "PUT"
                    and "items/" in upload_url
                    and "/content" in upload_url
                    and ":" not in upload_url.split("items/")[1].split("/")[0]
                ):
                    # Updating existing file by ID
                    resp = self._session.put(upload_url, headers=headers, data=f)
                else:
                    # Creating new file using :/path:/content
                    resp = self._session.put(upload_url, headers=headers, data=f)

            if resp.status_code not in {HTTP_OK, HTTP_CREATED}:
                raise RuntimeError(MSG_UPLOAD_FAILED % (filename, resp.status_code, resp.text))
            return resp.json()

        return self._retry_on_library_error(_do_upload)

    def _create_upload_session(
        self,
        parent_id: str,
        filename: str,
        document_library_id: str | None = None,
        existing_file_id: str | None = None,
    ) -> str:
        """
        Create an upload session for large files (>250MB).

        Args:
            parent_id: Remote parent folder ID (or 'root')
            filename: Name of the file to upload
            document_library_id: Document library ID. If not provided, uses the default.
            existing_file_id: If provided, create upload session for updating this file ID.

        Returns:
            Upload URL for the session.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        headers = self._get_headers()
        headers["Content-Type"] = "application/json"

        if existing_file_id:
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{existing_file_id}/createUploadSession"
        elif parent_id == "root":
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/root:/{filename}:/createUploadSession"
        else:
            url = f"https://graph.microsoft.com/v1.0/drives/{document_library_id}/items/{parent_id}:/{filename}:/createUploadSession"

        payload = {
            "item": {
                "@microsoft.graph.conflictBehavior": "replace",
                "name": filename,
            }
        }

        def _do_create():
            resp = self._session.post(url, headers=headers, json=payload)
            if resp.status_code not in {HTTP_OK, HTTP_CREATED}:
                raise RuntimeError(MSG_CREATE_UPLOAD_SESSION_FAILED % (filename, resp.status_code, resp.text))
            return resp.json()["uploadUrl"]

        return self._retry_on_library_error(_do_create)

    def _upload_large_file(
        self,
        local_path: Path,
        upload_url: str,
    ) -> dict:
        """
        Upload a large file using an upload session in chunks.

        Args:
            local_path: Local file path to upload
            upload_url: Upload session URL from createUploadSession

        Returns:
            The uploaded item dict.
        """
        file_size = local_path.stat().st_size
        headers = self._get_headers()
        headers["Content-Type"] = "application/octet-stream"

        def _do_upload():
            with local_path.open("rb") as f:
                offset = 0
                while offset < file_size:
                    chunk_size = min(UPLOAD_SESSION_CHUNK_SIZE, file_size - offset)
                    chunk = f.read(chunk_size)
                    if not chunk:
                        break

                    chunk_headers = headers.copy()
                    chunk_headers["Content-Range"] = f"bytes {offset}-{offset + len(chunk) - 1}/{file_size}"
                    chunk_headers["Content-Length"] = str(len(chunk))

                    resp = self._session.put(upload_url, headers=chunk_headers, data=chunk)

                    if resp.status_code in {200, 201}:
                        return resp.json()

                    if resp.status_code not in {202, 308}:
                        raise RuntimeError(MSG_UPLOAD_CHUNK_FAILED % (resp.status_code, resp.text))

                    offset += len(chunk)

            if offset >= file_size:
                resp = self._session.get(upload_url, headers=headers)
                if resp.status_code in {200, 201}:
                    return resp.json()
                raise RuntimeError(MSG_COMPLETE_UPLOAD_FAILED % (resp.status_code, resp.text))

            raise RuntimeError(MSG_UPLOAD_INCOMPLETE)

        return self._retry_on_library_error(_do_upload)

    def _upload_or_update_file(
        self,
        local_path: Path,
        parent_id: str,
        document_library_id: str | None = None,
    ) -> dict:
        """
        Upload or update a single file with retries, building a fresh upload session per attempt.

        Args:
            local_path: Local file path to upload
            parent_id: Remote parent folder ID (or 'root')
            document_library_id: Document library ID. If not provided, uses the default.

        Returns:
            The uploaded/updated item dict.
        """
        return self._retry_on_library_error(
            self._upload_or_update_file_once, local_path, parent_id, document_library_id
        )

    def _should_skip_local_item(self, name: str) -> bool:
        """Return True if local item should be skipped."""
        return self._should_skip(name) or self._is_temporary_workbook(name) or not self._is_safe_name(name)

    def _sync_local_file_to_remote(
        self,
        local_file: Path,
        parent_id: str,
        remote_items: dict,
        document_library_id: str | None,
    ) -> tuple[int, int]:
        """Sync a single local file to remote. Returns (uploaded_delta, updated_delta)."""
        name = local_file.name
        remote_item = remote_items.get(name)
        try:
            self._upload_or_update_file(local_file, parent_id, document_library_id)
        except (RequestException, OSError) as exc:
            logger.error("Failed to upload %s: %s", name, exc)
            raise
        else:
            if remote_item and "file" in remote_item:
                logger.info("Updated: %s", name)
                return 0, 1
            logger.info("Uploaded: %s", name)
            return 1, 0

    def _delete_remote_only_items(
        self,
        remote_items: dict,
        local_names: set,
        document_library_id: str | None,
    ) -> int:
        """Delete remote items not present locally. Returns error count."""
        import time

        errors = 0
        for name, remote_item in remote_items.items():
            if name in local_names or self._should_skip(name):
                continue
            attempts = 0
            while True:
                try:
                    logger.info("Deleting remote-only item: %s", name)
                    self._delete_library_item_recursive(remote_item["id"], document_library_id, name)
                    break
                except (RequestException, OSError, RuntimeError) as exc:
                    msg = str(exc)
                    if "423" in msg or "locked" in msg.lower() or "resourceLocked" in msg:
                        attempts += 1
                        if attempts <= MAX_DELETE_RETRIES:
                            logger.warning(
                                "Remote item %s locked (423); retrying in 5s (attempt %s/3)...", name, attempts
                            )
                            time.sleep(5)
                            continue
                        logger.warning("Remote item %s still locked after retries; skipping.", name)
                        errors += 1
                        break
                    errors += 1
                    logger.error("Failed to delete remote item %s: %s", name, exc)
                    break
        return errors

    def _sync_local_dir_to_library(
        self,
        local_folder: Path,
        parent_id: str,
        document_library_id: str | None = None,
        delete_remote_only: bool = True,
    ) -> tuple[int, int, int]:
        """
        Recursively sync a local directory tree to a remote folder:
        create missing folders, upload new files, update changed files,
        and optionally delete remote-only files/folders that no longer exist locally.
        """
        if document_library_id is None:
            document_library_id = self._get_default_document_library_id()

        if not local_folder.exists():
            raise FileNotFoundError(MSG_LOCAL_FOLDER_NOT_FOUND % local_folder)

        uploaded = 0
        updated = 0
        errors = 0

        remote_items = {item["name"]: item for item in self._list_children(parent_id, document_library_id)}
        local_names = set()

        for local_item in local_folder.iterdir():
            name = local_item.name
            local_names.add(name)

            if self._should_skip_local_item(name):
                logger.debug("Skipping local item: %s", name)
                continue

            if local_item.is_dir():
                remote_folder = self._get_or_create_folder(parent_id, name, document_library_id)
                u, up, e = self._sync_local_dir_to_library(
                    local_item, remote_folder["id"], document_library_id, delete_remote_only
                )
                uploaded += u
                updated += up
                errors += e
            elif local_item.is_file():
                try:
                    u, up = self._sync_local_file_to_remote(local_item, parent_id, remote_items, document_library_id)
                    uploaded += u
                    updated += up
                except (RequestException, OSError):  # fmt: skip
                    errors += 1

        if delete_remote_only:
            errors += self._delete_remote_only_items(remote_items, local_names, document_library_id)
        return uploaded, updated, errors

    def sync_local_to_library(
        self,
        local_folder: str | Path,
        remote_folder_path: str,
        document_library_id: str | None = None,
        delete_remote_only: bool = True,
    ) -> bool:
        """
        Public upload mirror: authenticate, ensure remote folder path,
        run _sync_local_dir_to_library, log summary, return success/failure.

        Args:
            local_folder: Local directory to sync
            remote_folder_path: Remote folder path like 'RSA/RSA_OneDrive'
            document_library_id: Document library ID. If not provided, uses the default.
            delete_remote_only: If True, delete remote items not present locally.
                               If False, only upload/update files without deleting.

        Returns:
            True on success, False on failure.
        """
        try:
            local_path = Path(local_folder)
            if not local_path.exists():
                raise FileNotFoundError(MSG_LOCAL_FOLDER_NOT_FOUND % local_path)

            # Resolve/create the remote folder path
            if remote_folder_path and remote_folder_path.strip("/"):
                remote_folder = self._get_or_create_folder_path(remote_folder_path, document_library_id)
                if remote_folder is None:
                    raise RuntimeError(MSG_RESOLVE_FOLDER_FAILED)
                parent_id = remote_folder["id"]
            else:
                parent_id = "root"

            # Sync
            uploaded, updated, errors = self._sync_local_dir_to_library(
                local_path, parent_id, document_library_id, delete_remote_only
            )
        except (RequestException, OSError, RuntimeError) as exc:
            logger.error("sync_local_to_library failed: %s", exc)
            return False
        else:
            logger.info("sync_local_to_library summary: uploaded=%s, updated=%s, errors=%s", uploaded, updated, errors)
            return errors == 0

    def upload_folder_to_library(
        self,
        local_folder: str | Path,
        document_library_id: str | None = None,
        extensions: tuple = (".xlsx",),
    ) -> bool:
        """
        Legacy top-level upload: upload only top-level files matching a set of extensions
        (e.g. .xlsx), skipping root-level files and temporary workbooks.

        Args:
            local_folder: Local directory containing files to upload
            document_library_id: Document library ID. If not provided, uses the default.
            extensions: File extensions to include (default: .xlsx)

        Returns:
            True on success, False on failure.
        """
        try:
            local_path = Path(local_folder)
            if not local_path.exists():
                raise FileNotFoundError(MSG_LOCAL_FOLDER_NOT_FOUND % local_path)

            if document_library_id is None:
                document_library_id = self._get_default_document_library_id()

            uploaded = 0
            errors = 0

            for local_file in local_path.iterdir():
                if not local_file.is_file():
                    continue
                if local_file.suffix.lower() not in extensions:
                    continue
                if self._is_temporary_workbook(local_file.name):
                    continue

                try:
                    self._upload_or_update_file(local_file, "root", document_library_id)
                    uploaded += 1
                    logger.info("Uploaded: %s", local_file.name)
                except (RequestException, OSError) as exc:
                    errors += 1
                    logger.error("Failed to upload %s: %s", local_file.name, exc)
        except (RequestException, OSError) as exc:
            logger.error("upload_folder_to_library failed: %s", exc)
            return False
        else:
            logger.info("upload_folder_to_library summary: uploaded=%s, errors=%s", uploaded, errors)
            return errors == 0

    # ---------- Local Mirror Validation ----------

    def _discover_expected_buckets(self, local_folder: Path) -> set[str]:
        """
        Scan Reports/ and ArchivedReports/ directories for Report#### files
        to compute the expected set of bucket folder names (0000-0099, etc.).

        Args:
            local_folder: Local mirror root folder

        Returns:
            Set of expected bucket folder names (e.g., {'0000-0099', '0100-0199'})
        """
        import re

        expected = set()
        bucket_pattern = re.compile(r"^(\d{4})-(\d{4})$")

        for subdir in ("Reports", "ArchivedReports"):
            reports_dir = local_folder / subdir
            if not reports_dir.exists():
                continue

            for item in reports_dir.iterdir():
                if item.is_file() and item.name.startswith("Report") and item.name[6:].isdigit():
                    # Extract report number from filename like "Report0042.xlsx"
                    try:
                        report_num = int(item.name[6:10])
                        bucket_start = (report_num // 100) * 100
                        bucket_end = bucket_start + 99
                        bucket_name = f"{bucket_start:04d}-{bucket_end:04d}"
                        expected.add(bucket_name)
                    except (ValueError, IndexError):  # fmt: skip
                        pass

        return expected

    def _ensure_overzicht(self, local_path: Path) -> Path:
        overview_dir = None
        for item in local_path.iterdir():
            if item.is_dir() and item.name.lower() == "overzicht":
                overview_dir = item
                break
        if overview_dir is None:
            overview_dir = local_path / "Overzicht"
            overview_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Created missing 'Overzicht' folder")
        return overview_dir

    def _has_overzicht_workbook(self, overview_dir: Path) -> bool:
        for item in overview_dir.iterdir():
            if item.is_file() and "overzicht" in item.name.lower() and "rapport" in item.name.lower():
                return True
        return False

    def _ensure_logs_folder(self, local_path: Path) -> None:
        logs_dir = local_path / "logs"
        if not logs_dir.exists():
            logs_dir.mkdir(parents=True, exist_ok=True)
            logger.info("Created missing 'logs' folder")

    def _ensure_bucket_folders(self, local_path: Path) -> tuple[bool, str]:
        expected_buckets = self._discover_expected_buckets(local_path)
        if not expected_buckets:
            return False, "No expected buckets found (no Report#### files in Reports/ or ArchivedReports/)"
        for bucket in expected_buckets:
            bucket_dir = local_path / bucket
            if not bucket_dir.exists():
                bucket_dir.mkdir(parents=True, exist_ok=True)
                logger.info("Created missing bucket folder: %s", bucket)
        existing_buckets = [b for b in expected_buckets if (local_path / b).exists()]
        if not existing_buckets:
            return False, "No bucket folders present in local mirror"
        return True, ""

    def validate_local_mirror(self, local_folder: Path) -> tuple[bool, str]:
        """
        Validate local mirror layout.
        """
        local_path = Path(local_folder)

        overview_dir = self._ensure_overzicht(local_path)
        if not self._has_overzicht_workbook(overview_dir):
            return False, "Missing '[RSA] Overzicht rapporten.xlsx' in Overzicht folder"

        self._ensure_logs_folder(local_path)
        ok, reason = self._ensure_bucket_folders(local_path)
        if not ok:
            return False, reason
        return True, "Local mirror layout is valid"

    # ---------- Run Log Management ----------

    def write_daily_run_log(
        self,
        local_folder: Path,
        status: str,
    ) -> None:
        """
        Write a dated run log entry.

        Appends a timestamped status line (e.g., POST_RUN_UPLOAD_START,
        POST_RUN_UPLOAD_DONE, POST_RUN_UPLOAD_FAILED) into a
        logs/run_YYYYMMDD.log file inside the local folder.

        Args:
            local_folder: Local mirror root folder
            status: Status string to log
        """
        from datetime import datetime

        local_path = Path(local_folder)
        logs_dir = local_path / "logs"
        logs_dir.mkdir(parents=True, exist_ok=True)

        today = datetime.now().strftime("%Y%m%d")
        log_file = logs_dir / f"run_{today}.log"

        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with log_file.open("a", encoding="utf-8") as f:
            f.write(f"{timestamp} - {status}\n")

    def prune_daily_run_logs(
        self,
        local_folder: Path,
        keep: int = 14,
    ) -> None:
        """
        Prune old daily run logs, keeping only the newest N files.

        Args:
            local_folder: Local mirror root folder
            keep: Number of recent log files to keep (default 14)
        """
        local_path = Path(local_folder)
        logs_dir = local_path / "logs"
        if not logs_dir.exists():
            return

        log_files = sorted(
            logs_dir.glob("run_*.log"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        for old_log in log_files[keep:]:
            try:
                old_log.unlink()
                logger.info("Pruned old run log: %s", old_log.name)
            except (RequestException, OSError) as exc:
                logger.warning("Failed to prune %s: %s", old_log.name, exc)

    # ---------- Token persistence ----------

    def _save_token(self, token_data: dict, token_file: Path) -> None:
        """Save token data to a JSON file."""
        with token_file.open("w", encoding="utf-8") as f:
            json.dump(token_data, f, indent=2)

    # ---------- Authentication ----------

    @classmethod
    def login_only(
        cls,
        client_id: str,
        tenant_id: str,
        scopes: list | None = None,
        token_file: Path | None = None,
    ) -> "SharepointClient":
        """
        Perform interactive browser login and persist token for future sessions.

        Use this classmethod when you only need to obtain and store a token — no
        SharePoint site is accessed, so no `site_url` is required. Later, construct
        a regular SharepointClient with a `site_url` and call `_load_credentials()`
        to silently reuse the persisted token.

        Args:
            client_id: Azure AD application client ID
            tenant_id: Azure AD tenant ID
            scopes: OAuth scopes required for SharePoint access
            token_file: Path to store the token. Defaults to 'sharepoint_token.json'.

        Returns:
            A SharepointClient instance configured for user-delegated auth with the
            persisted token loaded.

        Raises:
            RuntimeError: If login fails.
        """
        if token_file is None:
            token_file = Path("sharepoint_token.json")
        token_file = Path(token_file)

        authority = f"https://login.microsoftonline.com/{tenant_id}"
        app = msal.PublicClientApplication(
            client_id,
            authority=authority,
        )

        result = app.acquire_token_interactive(scopes=scopes or ["https://graph.microsoft.com/.default"])
        if "access_token" not in result:
            raise RuntimeError(MSG_TOKEN_FOUT % result.get("error_description"))

        result["expires_at"] = time.time() + result.get("expires_in", 3600)
        with token_file.open("w", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
        logger.info("Token opgeslagen in %s", token_file.resolve())

        return result["access_token"]

    def first_login(self, token_file: Path | None = None) -> "SharepointClient":
        """
        Perform interactive login via browser and persist token for future sessions.

        Convenience wrapper around `SharepointClient.login_only` using this instance's
        client_id, tenant_id and scopes.

        Args:
            token_file: Path to store the token. Defaults to 'sharepoint_token.json'.

        Returns:
            The access token string.

        Raises:
            RuntimeError: If login fails.
        """
        if not self.client_id or not self.tenant_id:
            raise ValueError("client_id and tenant_id are required")  # noqa: TRY003
        return SharepointClient.login_only(
            client_id=self.client_id,
            tenant_id=self.tenant_id,
            scopes=self.scopes,
            token_file=token_file,
        )

    def _load_credentials(self, token_file: Path | None = None) -> dict:
        """
        Load stored credential/token, detect expiry, and refresh automatically using refresh token.

        Args:
            token_file: Path to the token file. Defaults to 'sharepoint_token.json'.

        Returns:
            Token data dictionary with access_token, or empty dict if not found and login required.
        """
        if token_file is None:
            token_file = Path("sharepoint_token.json")
        token_file = Path(token_file)

        if not token_file.exists():
            return {}

        with token_file.open("r", encoding="utf-8") as f:
            token_data = json.load(f)

        expires_at = token_data.get("expires_at", 0)
        if time.time() > expires_at - 60:
            logger.info("Token verlopen of bijna verlopen, verversen...")
            refreshed = self._refresh_token(token_data, token_file)
            if refreshed:
                token_data = refreshed
            else:
                return {}

        return token_data

    def _refresh_token(self, token_data: dict, token_file: Path) -> dict:
        """
        Refresh the access token using a refresh token.

        Args:
            token_data: Current token data containing refresh_token.
            token_file: Path to save the refreshed token.

        Returns:
            Refreshed token data, or empty dict if refresh failed.
        """
        authority = f"https://login.microsoftonline.com/{self.tenant_id}"
        app = msal.PublicClientApplication(
            self.client_id,
            authority=authority,
        )

        refreshed = app.acquire_token_by_refresh_token(token_data.get("refresh_token"), self.scopes)

        if "access_token" in refreshed:
            refreshed["expires_at"] = time.time() + refreshed.get("expires_in", 3600)
            self._save_token(refreshed, token_file)
            return refreshed
        else:
            logger.warning("Kon token niet verversen: %s", refreshed.get("error_description"))
            return {}

    def _build_service(self, token_file: Path | None = None) -> requests.Session:
        """
        Construct an authenticated Microsoft Graph API HTTP session from persisted token.

        Args:
            token_file: Path to the token file. Defaults to 'sharepoint_token.json'.

        Returns:
            A requests.Session with Authorization header set.

        Raises:
            RuntimeError: If no valid token is available.
        """
        token_data = self._load_credentials(token_file)
        if not token_data or "access_token" not in token_data:
            raise RuntimeError(MSG_NO_VALID_TOKEN)

        session = requests.Session()
        session.headers.update(
            {
                "Authorization": f"Bearer {token_data['access_token']}",
                "Content-Type": "application/json",
            }
        )
        return session


# ---------- Microsoft Graph Uploader Abstraction ----------


@dataclass
class GraphUploadTarget:
    """
    Holds a document library ID and folder path identifying a SharePoint/OneDrive destination.
    """

    document_library_id: str
    folder_path: str


class MsGraphUploader:
    """
    Single-file Microsoft Graph uploader.

    Uploads a single local file to a GraphUploadTarget via the Microsoft Graph API.
    """

    def __init__(self, client: "SharepointClient"):
        self.client = client

    def upload_file(
        self,
        local_path: Path,
        target: GraphUploadTarget,
    ) -> dict:
        """
        Upload a single local file to a GraphUploadTarget.

        Args:
            local_path: Local file path to upload
            target: GraphUploadTarget with document_library_id and folder_path

        Returns:
            The uploaded item dict.
        """
        if not local_path.exists():
            raise FileNotFoundError(MSG_LOCAL_FILE_NOT_FOUND % local_path)

        # Resolve folder path
        if target.folder_path and target.folder_path.strip("/"):
            remote_folder = self.client._get_or_create_folder_path(target.folder_path, target.document_library_id)
            if remote_folder is None:
                raise RuntimeError(MSG_RESOLVE_FOLDER_FAILED)
            parent_id = remote_folder["id"]
        else:
            parent_id = "root"

        return self.client._upload_or_update_file(local_path, parent_id, target.document_library_id)


# ---------- Cross-Module Compatibility ----------


def report_bucket_name(report_number: int) -> str:
    """
    Compute the bucket folder name for a report number.

    Convention: <start>-<end> where start = (n // 100) * 100, end = start + 99
    e.g., report 42 -> '0000-0099', report 157 -> '0100-0199'

    Args:
        report_number: Report number

    Returns:
        Bucket folder name string.
    """
    bucket_start = (report_number // 100) * 100
    bucket_end = bucket_start + 99
    return f"{bucket_start:04d}-{bucket_end:04d}"


def report_sharepoint_url(
    site_url: str,
    document_library_name: str,
    report_number: int,
    filename: str,
) -> str:
    """
    Generate a SharePoint URL for a report workbook.

    Args:
        site_url: SharePoint site URL
        document_library_name: Document library name
        report_number: Report number
        filename: Workbook filename

    Returns:
        SharePoint URL string.
    """
    bucket = report_bucket_name(report_number)
    base = site_url.rstrip("/")
    return f"{base}/{document_library_name}/{bucket}/{filename}"


# ---------- Pipeline State Integration ----------


class DailyLibrarySyncGate:
    """
    External orchestrator polling gate.

    Observes an external pipeline-state store (SQLite) for
    'sharepoint_download' and 'sharepoint_upload' phases/statuses
    to coordinate when report execution may proceed.
    """

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)

    def wait_for_download(self, timeout: float = 3600, poll_interval: float = 30) -> bool:
        """
        Wait for sharepoint_download phase to complete.

        Args:
            timeout: Maximum wait time in seconds
            poll_interval: Poll interval in seconds

        Returns:
            True if download completed, False on timeout/error.
        """
        import sqlite3
        import time

        start = time.time()
        while time.time() - start < timeout:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    row = conn.execute(
                        "SELECT status FROM pipeline_state WHERE phase = 'sharepoint_download'"
                    ).fetchone()
                    if row and row["status"] == "completed":
                        return True
                    if row and row["status"] == "failed":
                        return False
            except sqlite3.Error as exc:
                logger.debug("DB poll error (download): %s", exc)
            time.sleep(poll_interval)
        return False

    def wait_for_upload(self, timeout: float = 3600, poll_interval: float = 30) -> bool:
        """
        Wait for sharepoint_upload phase to complete.

        Args:
            timeout: Maximum wait time in seconds
            poll_interval: Poll interval in seconds

        Returns:
            True if upload completed, False on timeout/error.
        """
        import sqlite3
        import time

        start = time.time()
        while time.time() - start < timeout:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    conn.row_factory = sqlite3.Row
                    row = conn.execute("SELECT status FROM pipeline_state WHERE phase = 'sharepoint_upload'").fetchone()
                    if row and row["status"] == "completed":
                        return True
                    if row and row["status"] == "failed":
                        return False
            except sqlite3.Error as exc:
                logger.debug("DB poll error (upload): %s", exc)
            time.sleep(poll_interval)
        return False


def upload_after_run(
    client: "SharepointClient",
    local_folder: str | Path,
    remote_folder_path: str,
    document_library_id: str,
    db_path: str | Path,
) -> bool:
    """
    Upload-after-run hook for ReportLoopRunner.on_run_complete.

    Sets pipeline-state phase to 'sharepoint_upload', uploads the local mirror
    via sync_local_to_library, and updates pipeline-state to 'completed'
    or 'failed' accordingly.

    Args:
        client: SharepointClient instance
        local_folder: Local mirror path
        remote_folder_path: Remote folder path
        document_library_id: Document library ID
        db_path: SQLite database path for pipeline state

    Returns:
        True on success, False on failure.
    """
    import sqlite3
    from datetime import datetime

    def set_phase(phase: str, status: str):
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO pipeline_state (phase, status, updated_at)
                VALUES (?, ?, ?)
                """,
                (phase, status, datetime.now().isoformat()),
            )
            conn.commit()

    set_phase("sharepoint_upload", "in_progress")
    try:
        # delete_remote_only=False: only upload/update files, don't delete remote-only items
        success = client.sync_local_to_library(
            local_folder, remote_folder_path, document_library_id, delete_remote_only=False
        )
        set_phase("sharepoint_upload", "completed" if success else "failed")
    except (RequestException, OSError, RuntimeError) as exc:
        logger.error("upload_after_run failed: %s", exc)
        set_phase("sharepoint_upload", "failed")
        return False
    else:
        return success


# ---------- CLI Interface ----------


def _build_arg_parser() -> "argparse.ArgumentParser":
    import argparse

    parser = argparse.ArgumentParser(description="SharePoint CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--client-id", required=True, help="Azure AD client ID")
    common.add_argument("--tenant-id", required=True, help="Azure AD tenant ID")
    common.add_argument("--site-url", required=True, help="SharePoint site URL")
    common.add_argument("--document-library-id", help="Document library ID (optional, uses default)")
    common.add_argument("--token-file", default="sharepoint_token.json", help="Token file path")

    login_parser = subparsers.add_parser("login", parents=[common], help="Perform interactive login and persist token")
    login_parser.add_argument("--client-secret", help="Client secret (optional for device code flow)")

    sync_down_parser = subparsers.add_parser(
        "sync-down", parents=[common], help="Mirror SharePoint folder to local folder"
    )
    sync_down_parser.add_argument("--remote-path", default="", help="Remote folder path (empty = entire library)")
    sync_down_parser.add_argument("--local-folder", required=True, help="Local folder to mirror into")

    sync_up_parser = subparsers.add_parser("sync-up", parents=[common], help="Mirror local folder to SharePoint folder")
    sync_up_parser.add_argument("--local-folder", required=True, help="Local folder to sync")
    sync_up_parser.add_argument("--remote-path", required=True, help="Remote folder path")
    sync_up_parser.add_argument(
        "--delete-remote-only",
        action="store_true",
        default=False,
        help="Delete remote items not present locally (default: False)",
    )

    upload_parser = subparsers.add_parser("upload", parents=[common], help="Legacy top-level file upload")
    upload_parser.add_argument("--local-folder", required=True, help="Local folder containing files")
    upload_parser.add_argument("--extensions", default=".xlsx", help="Comma-separated extensions (e.g., .xlsx,.pdf)")

    return parser


def _create_client_for_args(args):
    if args.command == "login":
        return SharepointClient(
            client_id=args.client_id,
            tenant_id=args.tenant_id,
            client_secret=getattr(args, "client_secret", None) or "",
            site_url=args.site_url,
        )
    return SharepointClient(
        client_id=args.client_id,
        tenant_id=args.tenant_id,
        client_secret="",
        site_url=args.site_url,
        use_client_credentials=False,
        token_file=args.token_file,
    )


def _run_command(client, args) -> int:
    if args.command == "login":
        client.first_login(args.token_file)
        return 0
    if args.command == "sync-down":
        success = client.sync_library_to_local(
            args.remote_path,
            args.local_folder,
            args.document_library_id,
        )
        return 0 if success else 1
    if args.command == "sync-up":
        success = client.sync_local_to_library(
            args.local_folder,
            args.remote_path,
            args.document_library_id,
            delete_remote_only=args.delete_remote_only,
        )
        return 0 if success else 1
    if args.command == "upload":
        extensions = tuple(e.strip() for e in args.extensions.split(","))
        success = client.upload_folder_to_library(
            args.local_folder,
            args.document_library_id,
            extensions,
        )
        return 0 if success else 1
    return 1


def _main():
    """Command-line interface for SharepointClient."""
    parser = _build_arg_parser()
    args = parser.parse_args()
    client = _create_client_for_args(args)
    try:
        return _run_command(client, args)
    except (RequestException, OSError):  # fmt: skip
        return 1


if __name__ == "__main__":
    import sys

    # If command-line args provided (beyond script name), run CLI
    if len(sys.argv) > 1:
        sys.exit(_main())

    # Otherwise run the original test code
    import os

    settings = load_settings("settings.json")

    client = SharepointClient(
        client_id=os.getenv("CLIENT_ID"),
        tenant_id=os.getenv("TENANT_ID"),
        client_secret=os.getenv("SECRET"),
        site_url=settings["sharepoint"]["site_url"],
    )

    try:
        token = client.get_access_token()
    except (RequestException, OSError) as e:  # demo code - token optional, log and continue
        logger.debug("Demo token acquisition failed: %s", e)

    client.list_document_libraries()

    client.list_root_items()
