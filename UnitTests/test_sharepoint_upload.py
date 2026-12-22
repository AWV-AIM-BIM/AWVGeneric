import time
from unittest.mock import MagicMock, patch

import pytest

from API.clients.sharepoint import (
    HTTP_OK,
    SharepointClient,
    SharepointCredentials,
)


class _FakeResponse:
    def __init__(self, status_code, json_data=None, text=""):
        self.status_code = status_code
        self._json = json_data or {}
        self.text = text

    def json(self):
        return dict(self._json)


class _FakeSession:
    def __init__(self, put_response):
        self.put_response = put_response
        self.put_calls = []

    def put(self, url, headers=None, data=None):
        self.put_calls.append((url, headers, data))
        return self.put_response

    def close(self):
        pass


def _make_client(put_response=None, existing=None, lib_id="lib-123"):
    with patch.object(SharepointClient, "_init_msal_app", return_value=MagicMock()):
        client = SharepointClient(
            credentials=SharepointCredentials(
                client_id="cid",
                tenant_id="tid",
                site_url="https://example.com/sites/root",
                client_secret="secret",
            ),
        )
    client._access_token = "test-token"
    client._token_expires_at = time.time() + 3600
    client._get_default_document_library_id = MagicMock(return_value=lib_id)
    client._get_headers = MagicMock(return_value={"Authorization": "Bearer tok"})
    client._find_child_by_name = MagicMock(return_value=existing)
    client._delete_library_item_recursive = MagicMock()
    client._create_upload_session = MagicMock(return_value="https://upload-session")
    client._upload_large_file = MagicMock(return_value={"id": "large-file-id"})
    client._session = _FakeSession(put_response or _FakeResponse(HTTP_OK, {"id": "new-file-id"}))  # type: ignore
    client._retry_on_library_error = lambda func: func()
    return client


# ---------- error paths ----------


def test_upload_file_not_found(tmp_path):
    missing = tmp_path / "does-not-exist.xlsx"
    client = _make_client()
    with pytest.raises(FileNotFoundError, match="Local file not found"):
        client._upload_or_update_file_once(missing, "parent-1")


def test_upload_illegal_filename_chars(tmp_path):
    bad = tmp_path / "bad:name.xlsx"
    bad.write_bytes(b"content")
    client = _make_client()
    with pytest.raises(ValueError, match="Illegal character"):
        client._upload_or_update_file_once(bad, "parent-1")


# ---------- create new file ----------


def test_upload_create_new_root_parent(tmp_path):
    f = tmp_path / "report.xlsx"
    f.write_bytes(b"content")
    client = _make_client()
    result = client._upload_or_update_file_once(f, "root")
    assert result == {"id": "new-file-id"}
    url = client._session.put_calls[0][0]
    assert "root:/report.xlsx:/content" in url


def test_upload_create_new_non_root_parent(tmp_path):
    f = tmp_path / "report.xlsx"
    f.write_bytes(b"content")
    client = _make_client()
    result = client._upload_or_update_file_once(f, "folder-42")
    assert result == {"id": "new-file-id"}
    url = client._session.put_calls[0][0]
    assert "items/folder-42:/report.xlsx:/content" in url


def test_upload_update_existing_file(tmp_path):
    f = tmp_path / "report.xlsx"
    f.write_bytes(b"content")
    existing = {"file": True, "id": "existing-file-7"}
    client = _make_client(existing=existing)
    result = client._upload_or_update_file_once(f, "parent-1")
    assert result == {"id": "new-file-id"}
    url = client._session.put_calls[0][0]
    assert "items/existing-file-7/content" in url


def test_upload_folder_conflict_then_create(tmp_path):
    f = tmp_path / "report.xlsx"
    f.write_bytes(b"content")
    existing_folder = {"folder": True, "id": "folder-id-9"}
    client = _make_client(existing=existing_folder)
    result = client._upload_or_update_file_once(f, "parent-1")
    assert result == {"id": "new-file-id"}
    client._delete_library_item_recursive.assert_called_once_with("folder-id-9", "lib-123", "report.xlsx")


# ---------- upload failure ----------


def test_upload_raises_on_non_ok(tmp_path):
    f = tmp_path / "report.xlsx"
    f.write_bytes(b"content")
    client = _make_client(put_response=_FakeResponse(500, text="boom"))
    with pytest.raises(RuntimeError, match="Failed to upload"):
        client._upload_or_update_file_once(f, "parent-1")


# ---------- large file upload session path ----------


def test_upload_large_file_uses_upload_session(tmp_path, monkeypatch):
    f = tmp_path / "huge.bin"
    f.write_bytes(b"content")
    monkeypatch.setattr("API.clients.sharepoint.MAX_SIMPLE_UPLOAD_SIZE", 0)
    client = _make_client()
    result = client._upload_or_update_file_once(f, "parent-1")
    client._create_upload_session.assert_called_once()
    client._upload_large_file.assert_called_once_with(f, "https://upload-session")
    assert result == {"id": "large-file-id"}
