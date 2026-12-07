"""
OneDrive Client for Microsoft Graph API Integration

This module provides a client for interacting with Microsoft OneDrive through the Graph API.
It handles authentication using MSAL (Microsoft Authentication Library) and provides methods
for common OneDrive operations like listing, uploading, and downloading files.

Notes:
- Uses OAuth 2.0 for authentication with interactive login flow
- Tokens are persisted locally and automatically refreshed when expired
- Designed for personal Microsoft accounts (consumers authority)
- Requires MSAL and requests libraries
"""

import logging
import json
import time
from pathlib import Path

import msal
import requests

from API.auth.settings import load_settings
from API.constants.http import HTTP_OK

logger = logging.getLogger(__name__)

# Configure logging for the module
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S")


MSG_LOGIN_FOUT = "Login fout: %s"


class OneDriveClient:
    """
    Client for interacting with Microsoft OneDrive via the Graph API.

    This client handles authentication, token management, and provides methods for
    common OneDrive operations such as listing, uploading, and downloading files.

    Notes:
    - Authentication is handled via MSAL (Microsoft Authentication Library)
    - Tokens are stored locally and automatically refreshed
    - First use requires interactive login via browser
    - Subsequent uses will reuse the stored token

    Attributes:
        client_id (str): Azure AD application client ID
        token_file (Path): Path to the file where tokens are stored
        authority (str): Microsoft authentication authority URL
        scopes (list): OAuth scopes required for OneDrive access
        app (PublicClientApplication): MSAL application instance
    """

    def __init__(
        self,
        client_id: str,
        token_file: Path,
        authority: str = "https://login.microsoftonline.com/consumers",
        scopes: list | None = None,
    ):
        """
        Initialize the OneDrive client.

        Args:
            client_id: Azure AD application (client) ID
            token_file: Path where the authentication token will be stored
            authority: Microsoft login authority URL (default: consumers for personal accounts)
            scopes: List of OAuth scopes (default: ["Files.ReadWrite.All"])

        Notes:
            - The 'consumers' authority is for personal Microsoft accounts
            - Use 'organizations' or a tenant ID for work/school accounts
            - Default scope allows reading and writing all files the user can access

            OneNote scope options:
            - "Notes.Read": Read-only access to OneNote notebooks and sections
            - "Notes.ReadWrite": Read and write access to OneNote notebooks and sections
            - "Notes.Create": Create new notebooks and sections in OneNote
            - "Notes.ReadWrite.All": Full read/write access to all OneNote content the user can access
            - "Notes.ReadWrite.CreatedByApp": Write access only to notes created by this app

            For OneDrive files:
            - "Files.Read": Read-only access to files
            - "Files.ReadWrite": Read and write access to files
            - "Files.ReadWrite.All": Access to all files the user can access
            - "Files.ReadWrite.AppFolder": Access to app-specific folder in OneDrive
        """
        self.client_id = client_id
        self.token_file = Path(token_file)
        self.authority = authority
        self.scopes = scopes or ["Files.ReadWrite.All", "Notes.ReadWrite.All"]
        self.app = msal.PublicClientApplication(self.client_id, authority=self.authority)

    # ---------- Token persistence ----------
    def _load_token(self) -> dict:
        if not self.token_file.exists():
            return {}
        with self.token_file.open("r") as f:
            return json.load(f)

    def _save_token(self, token_data: dict):
        with self.token_file.open("w") as f:
            json.dump(token_data, f, indent=2)

    # ---------- Authentication ----------
    def login_interactive(self):
        """Perform an interactive login and save the token."""
        result = self.app.acquire_token_interactive(scopes=self.scopes)
        if "access_token" not in result:
            raise RuntimeError(MSG_LOGIN_FOUT % result.get("error_description"))
        result["expires_at"] = time.time() + result.get("expires_in", 3600)
        self._save_token(result)
        logger.info("Token opgeslagen in %s", self.token_file.resolve())

    def get_access_token(self) -> str:
        """Return a valid access token, refreshing if needed."""
        token_data = self._load_token()
        if not token_data:
            logger.info("Geen token gevonden. Start interactieve login...")
            self.login_interactive()
            token_data = self._load_token()

        expires_at = token_data.get("expires_at", 0)
        if time.time() > expires_at - 60:
            logger.info("Token verlopen of bijna verlopen, verversen...")
            refreshed = self.app.acquire_token_by_refresh_token(token_data.get("refresh_token"), self.scopes)
            if "access_token" in refreshed:
                refreshed["expires_at"] = time.time() + refreshed.get("expires_in", 3600)
                self._save_token(refreshed)
                token_data = refreshed
            else:
                logger.info("Kon token niet verversen. Nieuwe login vereist.")
                self.login_interactive()
                token_data = self._load_token()
        else:
            logger.info("Bestaande token is nog geldig.")

        return token_data["access_token"]

    # ---------- Graph API calls ----------
    def list_root_files(self):
        """List files/folders in the root of the user's OneDrive."""
        access_token = self.get_access_token()
        headers = {"Authorization": f"Bearer {access_token}"}
        url = "https://graph.microsoft.com/v1.0/me/drive/root/children"
        resp = requests.get(url, headers=headers)

        if resp.status_code == HTTP_OK:
            items = resp.json().get("value", [])
            for item in items:
                soort = "Map" if "folder" in item else "Bestand"
        else:
            pass

    def list_folder_files(self):
        """List files/folders in a specific directory of the user's OneDrive."""
        raise NotImplementedError

    def delete_file(self):
        raise NotImplementedError

    def download_file_by_name(self, filename: str, save_path: Path):
        """Zoekt bestand in root en downloadt het lokaal."""
        access_token = self.get_access_token()
        headers = {"Authorization": f"Bearer {access_token}"}

        # Zoek het bestand in de root
        list_url = "https://graph.microsoft.com/v1.0/me/drive/root/children"
        resp = requests.get(list_url, headers=headers)
        if resp.status_code != HTTP_OK:
            logger.error("Fout bij ophalen lijst: %s - %s", resp.status_code, resp.text)
            return

        items = resp.json().get("value", [])
        match = next((i for i in items if i["name"].lower() == filename.lower()), None)
        if not match:
            logger.warning("Bestand '%s' niet gevonden in root", filename)
            return

        file_id = match["id"]
        download_url = f"https://graph.microsoft.com/v1.0/me/drive/items/{file_id}/content"
        download_resp = requests.get(download_url, headers=headers, stream=True)

        if download_resp.status_code == HTTP_OK:
            with save_path.open("wb") as f:
                for chunk in download_resp.iter_content(chunk_size=8192):
                    f.write(chunk)
            logger.info("✅ Bestand '%s' gedownload naar %s", filename, save_path)
        else:
            logger.error("Fout bij downloaden: %s - %s", download_resp.status_code, download_resp.text)

    def upload_file(self, local_path: Path, onedrive_path: str | None = None):
        """
        Uploadt een bestand naar OneDrive.
        :param local_path: Lokaal pad naar bestand
        :param onedrive_path: Pad + bestandsnaam in OneDrive (default = root + bestandsnaam)
        """
        access_token = self.get_access_token()
        headers = {"Authorization": f"Bearer {access_token}", "Content-Type": "application/octet-stream"}

        local_path = Path(local_path)
        if not local_path.exists():
            logger.error("Lokaal bestand '%s' bestaat niet", local_path)
            return

        if not onedrive_path:
            onedrive_path = local_path.name  # zelfde bestandsnaam

        url = f"https://graph.microsoft.com/v1.0/me/drive/root:/{onedrive_path}:/content"
        logger.info("⏫ Uploaden van '%s' naar '%s' in OneDrive...", local_path, onedrive_path)

        with local_path.open("rb") as f:
            resp = requests.put(url, headers=headers, data=f)

        if resp.status_code in {200, 201}:
            logger.info("✅ Bestand succesvol geüpload als '%s'", onedrive_path)
        else:
            logger.error("Fout bij upload: %s - %s", resp.status_code, resp.text)


# ---------- Gebruik ----------
if __name__ == "__main__":
    settings = load_settings()

    client = OneDriveClient(
        client_id=settings.get("azure", {}).get("client_id") or "",
        token_file=Path(settings.get("files", {}).get("token_file") or "token_onedrive.json"),
    )

    client.list_root_files()

    client.download_file_by_name("settings_loader.py", Path("settings_loader.py"))

    client.upload_file(Path("settings_loader.py"))
