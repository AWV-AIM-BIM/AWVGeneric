import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from requests.exceptions import RequestException

from API.clients.sharepoint import (
    SharepointClient,
    SharepointCredentials,
)


def _make_client():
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
    client._get_default_document_library_id = MagicMock(return_value="lib-123")
    client._get_headers = MagicMock(return_value={"Authorization": "Bearer tok"})
    client._list_children = MagicMock(return_value=[])
    client._get_or_create_folder = MagicMock(return_value={"id": "remote-folder-id", "name": "sub", "folder": {}})
    client._delete_remote_only_items = MagicMock(return_value=0)
    client._upload_or_update_file = MagicMock()
    return client


def _fake_remote_item(name, is_file=True):
    item = {"name": name}
    if is_file:
        item["file"] = {}
    return item


# ---------- _sync_local_dir_to_library ----------


def test_sync_missing_local_folder_raises(tmp_path):
    client = _make_client()
    missing = tmp_path / "does-not-exist"
    with pytest.raises(FileNotFoundError, match="Local folder not found"):
        client._sync_local_dir_to_library(missing, "root")


def test_sync_empty_folder_returns_zeros(tmp_path):
    client = _make_client()
    empty = tmp_path / "empty"
    empty.mkdir()
    assert client._sync_local_dir_to_library(empty, "root") == (0, 0, 0)


def test_sync_uses_default_document_library_id(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_dir_to_library(folder, "root")
    client._get_default_document_library_id.assert_called_once()


def test_sync_passes_explicit_document_library_id(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_dir_to_library(folder, "root", document_library_id="explicit-lib")
    client._get_default_document_library_id.assert_not_called()


def test_sync_skips_local_item(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._should_skip_local_item = MagicMock(return_value=True)
    client._sync_local_file_to_remote = MagicMock(return_value=(1, 0))
    assert client._sync_local_dir_to_library(folder, "root") == (0, 0, 0)
    client._sync_local_file_to_remote.assert_not_called()


def test_sync_uploads_new_file(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_file_to_remote = MagicMock(return_value=(1, 0))
    assert client._sync_local_dir_to_library(folder, "root") == (1, 0, 0)


def test_sync_updates_existing_file(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_file_to_remote = MagicMock(return_value=(0, 1))
    assert client._sync_local_dir_to_library(folder, "root") == (0, 1, 0)


def test_sync_file_upload_error_increments_errors(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_file_to_remote = MagicMock(side_effect=RequestException("net"))
    assert client._sync_local_dir_to_library(folder, "root") == (0, 0, 1)


def test_sync_file_os_error_increments_errors(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_file_to_remote = MagicMock(side_effect=OSError("disk"))
    assert client._sync_local_dir_to_library(folder, "root") == (0, 0, 1)


def test_sync_recurse_into_subdirectory(tmp_path):
    client = _make_client()
    root = tmp_path / "root"
    root.mkdir()
    (root / "top.txt").write_bytes(b"top")
    sub = root / "sub"
    sub.mkdir()
    (sub / "inner.txt").write_bytes(b"inner")
    client._sync_local_file_to_remote = MagicMock(return_value=(1, 0))
    assert client._sync_local_dir_to_library(root, "root-parent") == (2, 0, 0)
    assert client._get_or_create_folder.call_count == 1


def test_sync_delete_remote_only_true_calls_delete(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_dir_to_library(folder, "root", delete_remote_only=True)
    client._delete_remote_only_items.assert_called_once()


def test_sync_delete_remote_only_false_skips_delete(tmp_path):
    client = _make_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    client._sync_local_dir_to_library(folder, "root", delete_remote_only=False)
    client._delete_remote_only_items.assert_not_called()


# ---------- _sync_local_file_to_remote ----------


def test_sync_local_file_to_remote_existing_file_updated():
    client = _make_client()
    local_file = SimpleNamespace(name="a.txt")
    remote_items = {"a.txt": _fake_remote_item("a.txt", is_file=True)}
    assert client._sync_local_file_to_remote(local_file, "parent", remote_items, "lib-123") == (0, 1)


def test_sync_local_file_to_remote_new_file_uploaded():
    client = _make_client()
    local_file = SimpleNamespace(name="new.txt")
    remote_items = {}
    assert client._sync_local_file_to_remote(local_file, "parent", remote_items, "lib-123") == (1, 0)


def test_sync_local_file_to_remote_remote_is_folder_uploads():
    client = _make_client()
    local_file = SimpleNamespace(name="a.txt")
    remote_items = {"a.txt": _fake_remote_item("a.txt", is_file=False)}
    assert client._sync_local_file_to_remote(local_file, "parent", remote_items, "lib-123") == (1, 0)


def test_sync_local_file_to_remote_upload_fails_propagates():
    client = _make_client()
    client._upload_or_update_file = MagicMock(side_effect=RequestException("net"))
    local_file = SimpleNamespace(name="a.txt")
    remote_items = {}
    with pytest.raises(RequestException):
        client._sync_local_file_to_remote(local_file, "parent", remote_items, "lib-123")


# ---------- _should_skip_local_item ----------


def test_should_skip_local_item_skip_set():
    client = _make_client()
    assert client._should_skip_local_item("archief") is True
    assert client._should_skip_local_item("logs") is True


def test_should_skip_local_item_temporary_workbook():
    client = _make_client()
    assert client._should_skip_local_item("~$Book1.xlsx") is True
    assert client._should_skip_local_item("report_tmp_.xlsx") is True
    assert client._should_skip_local_item("data.lock") is True


def test_should_skip_local_item_unsafe_name():
    client = _make_client()
    assert client._should_skip_local_item(".") is True
    assert client._should_skip_local_item("..") is True


def test_should_skip_local_item_safe_name():
    client = _make_client()
    assert client._should_skip_local_item("report.xlsx") is False
    assert client._should_skip_local_item("sub-folder") is False
