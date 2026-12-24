import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from requests.exceptions import RequestException

from API.clients.sharepoint import (
    HTTP_CREATED,
    HTTP_OK,
    SharepointClient,
    SharepointCredentials,
    _run_command,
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


# ---------- _delete_remote_only_items ----------


def _fake_delete_client():
    client = _make_client()
    del client._delete_remote_only_items  # use the real method, not the mock
    client._should_skip = MagicMock(return_value=False)
    client._delete_library_item_recursive = MagicMock()
    return client


def test_delete_remote_only_items_skips_names_in_local_names():
    client = _fake_delete_client()
    remote_items = {"keep.txt": {"name": "keep.txt", "id": "keep.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, {"keep.txt"}, "lib-123")
    assert errors == 0
    client._delete_library_item_recursive.assert_not_called()


def test_delete_remote_only_items_skips_should_skip_names():
    client = _fake_delete_client()
    client._should_skip = MagicMock(return_value=True)
    remote_items = {"junk.txt": {"name": "junk.txt", "id": "junk.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 0
    client._delete_library_item_recursive.assert_not_called()


def test_delete_remote_only_items_deletes_successfully():
    client = _fake_delete_client()
    remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 0
    client._delete_library_item_recursive.assert_called_once_with("stale.txt-id", "lib-123", "stale.txt")


def test_delete_remote_only_items_non_locked_error_counts():
    client = _fake_delete_client()
    client._delete_library_item_recursive = MagicMock(side_effect=RequestException("404 not found"))
    remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 1
    client._delete_library_item_recursive.assert_called_once()


def test_delete_remote_only_items_locked_retries_then_gives_up():
    client = _fake_delete_client()
    with patch("time.sleep"):
        client._delete_library_item_recursive = MagicMock(side_effect=RequestException("423 locked resourceLocked"))
    remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 1


# ---------- _download_tree ----------


def _fake_download_client():
    client = _make_client()
    client._should_skip_remote_item = MagicMock(return_value=False)
    client._download_file = MagicMock()
    return client


def test_download_tree_uses_default_document_library_id(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[])
    client._download_tree("root", local_folder)
    client._get_default_document_library_id.assert_called_once()


def test_download_tree_explicit_document_library_id(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[])
    client._download_tree("root", local_folder, document_library_id="explicit-lib")
    client._get_default_document_library_id.assert_not_called()


def test_download_tree_empty_items_no_downloads(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[])
    with patch("API.clients.sharepoint.ThreadPoolExecutor") as mock_tpe:
        client._download_tree("root", local_folder)
        mock_tpe.assert_not_called()


def test_download_tree_skips_remote_item(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[{"name": "skip.txt", "id": "1", "file": {}}])
    client._should_skip_remote_item = MagicMock(return_value=True)
    client._download_tree("root", local_folder)
    client._download_file.assert_not_called()


def test_download_tree_folder_item_creates_dir_and_recurses(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(
        side_effect=[
            [{"name": "sub", "id": "sub-id", "folder": {}}],  # root level
            [],  # sub level (recursion returns empty)
        ]
    )
    client._download_tree("root", local_folder, is_root=False)
    assert (local_folder / "sub").is_dir()
    assert client._list_children.call_count == 2


def test_download_tree_file_item_queues_download(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[{"name": "a.txt", "id": "file-id", "file": {}}])
    with (
        patch("API.clients.sharepoint.ThreadPoolExecutor") as mock_tpe,
        patch("API.clients.sharepoint.as_completed") as mock_ac,
    ):
        mock_executor = MagicMock()
        mock_tpe.return_value.__enter__.return_value = mock_executor
        mock_future = MagicMock()
        mock_executor.submit.return_value = mock_future
        mock_ac.return_value = [mock_future]
        client._download_tree("root", local_folder)
        mock_executor.submit.assert_called_once_with(
            client._download_file, "file-id", local_folder / "a.txt", "lib-123"
        )
        mock_future.result.assert_called_once()


def test_download_tree_neither_folder_nor_file_ignored(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[{"name": "weird", "id": "1"}])
    with patch("API.clients.sharepoint.ThreadPoolExecutor") as mock_tpe:
        client._download_tree("root", local_folder)
        mock_tpe.assert_not_called()


def test_download_tree_download_failure_reraises(tmp_path):
    client = _fake_download_client()
    local_folder = tmp_path / "local"
    local_folder.mkdir()
    client._list_children = MagicMock(return_value=[{"name": "a.txt", "id": "file-id", "file": {}}])
    client._download_file = MagicMock(side_effect=RequestException("net down"))
    with (
        patch("API.clients.sharepoint.ThreadPoolExecutor") as mock_tpe,
        patch("API.clients.sharepoint.as_completed") as mock_ac,
    ):
        mock_executor = MagicMock()
        mock_tpe.return_value.__enter__.return_value = mock_executor
        mock_future = MagicMock()
        mock_future.result = MagicMock(side_effect=RequestException("net down"))
        mock_executor.submit.return_value = mock_future
        mock_ac.return_value = [mock_future]
        with pytest.raises(RequestException):
            client._download_tree("root", local_folder)


def test_delete_remote_only_items_locked_retries_then_succeeds():
    client = _fake_delete_client()
    with patch("time.sleep"):
        client._delete_library_item_recursive = MagicMock(
            side_effect=[
                RequestException("423 locked"),
                RequestException("locked"),
                None,
            ]
        )
        remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
        errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 0
    assert client._delete_library_item_recursive.call_count == 3


def test_delete_remote_only_items_oserror_counts():
    client = _fake_delete_client()
    client._delete_library_item_recursive = MagicMock(side_effect=OSError("disk"))
    remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 1


def test_delete_remote_only_items_runtime_error_counts():
    client = _fake_delete_client()
    client._delete_library_item_recursive = MagicMock(side_effect=RuntimeError("boom"))
    remote_items = {"stale.txt": {"name": "stale.txt", "id": "stale.txt-id", "file": {}}}
    errors = client._delete_remote_only_items(remote_items, set(), "lib-123")
    assert errors == 1


# ---------- upload_folder_to_library ----------


def _make_upload_client():
    client = _make_client()
    client._is_temporary_workbook = MagicMock(return_value=False)
    client._upload_or_update_file = MagicMock()
    return client


def test_upload_folder_not_found_returns_false(tmp_path):
    client = _make_upload_client()
    missing = tmp_path / "does-not-exist"
    assert client.upload_folder_to_library(missing) is False


def test_upload_folder_uses_default_document_library_id(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.xlsx").write_bytes(b"x")
    client.upload_folder_to_library(folder)
    client._get_default_document_library_id.assert_called_once()


def test_upload_folder_explicit_document_library_id(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.xlsx").write_bytes(b"x")
    client.upload_folder_to_library(folder, document_library_id="explicit-lib")
    client._get_default_document_library_id.assert_not_called()


def test_upload_folder_empty_returns_true(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    assert client.upload_folder_to_library(folder) is True
    client._upload_or_update_file.assert_not_called()


def test_upload_folder_matching_extension_uploaded(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    f = folder / "a.xlsx"
    f.write_bytes(b"x")
    assert client.upload_folder_to_library(folder) is True
    client._upload_or_update_file.assert_called_once_with(f, "root", "lib-123")


def test_upload_folder_non_matching_extension_skipped(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.txt").write_bytes(b"x")
    assert client.upload_folder_to_library(folder) is True
    client._upload_or_update_file.assert_not_called()


def test_upload_folder_temp_workbook_skipped(tmp_path):
    client = _make_upload_client()
    client._is_temporary_workbook = MagicMock(return_value=True)
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "a.xlsx").write_bytes(b"x")
    assert client.upload_folder_to_library(folder) is True
    client._upload_or_update_file.assert_not_called()


def test_upload_folder_subdir_skipped(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "sub").mkdir()
    assert client.upload_folder_to_library(folder) is True
    client._upload_or_update_file.assert_not_called()


def test_upload_folder_upload_failure_counts_error_returns_false(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    f = folder / "a.xlsx"
    f.write_bytes(b"x")
    client._upload_or_update_file = MagicMock(side_effect=RequestException("net"))
    assert client.upload_folder_to_library(folder) is False


def test_upload_folder_upload_os_error_counts_error_returns_false(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    f = folder / "a.xlsx"
    f.write_bytes(b"x")
    client._upload_or_update_file = MagicMock(side_effect=OSError("disk"))
    assert client.upload_folder_to_library(folder) is False


def test_upload_folder_mixed_success_and_failure_returns_false(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    (folder / "good.xlsx").write_bytes(b"x")
    (folder / "bad.xlsx").write_bytes(b"x")
    client._upload_or_update_file = MagicMock(side_effect=[None, RequestException("net")])
    assert client.upload_folder_to_library(folder) is False


def test_upload_folder_outer_os_error_returns_false(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    client._get_default_document_library_id = MagicMock(side_effect=OSError("boom"))
    assert client.upload_folder_to_library(folder) is False


def test_upload_folder_outer_request_exception_returns_false(tmp_path):
    client = _make_upload_client()
    folder = tmp_path / "f"
    folder.mkdir()
    client._get_default_document_library_id = MagicMock(side_effect=RequestException("boom"))
    assert client.upload_folder_to_library(folder) is False


# ---------- _get_or_create_folder ----------


def test_get_or_create_folder_uses_default_document_library_id():
    client = _make_client()
    del client._get_or_create_folder  # use the real method
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-folder-id", "name": "new", "folder": {}}
    client._session.post.return_value = post_resp

    client._get_or_create_folder("root", "new")

    client._get_default_document_library_id.assert_called_once()
    client._session.post.assert_called_once()


def test_get_or_create_folder_explicit_document_library_id():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-folder-id", "name": "new", "folder": {}}
    client._session.post.return_value = post_resp

    client._get_or_create_folder("root", "new", document_library_id="explicit-lib")

    client._get_default_document_library_id.assert_not_called()


def test_get_or_create_folder_root_url():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-folder-id", "name": "new", "folder": {}}
    client._session.post.return_value = post_resp

    client._get_or_create_folder("root", "new")

    create_url = client._session.post.call_args[0][0]
    assert "/drives/lib-123/root/children" in create_url


def test_get_or_create_folder_non_root_url():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-folder-id", "name": "new", "folder": {}}
    client._session.post.return_value = post_resp

    client._get_or_create_folder("parent-id", "new")

    create_url = client._session.post.call_args[0][0]
    assert "/drives/lib-123/items/parent-id/children" in create_url


def test_get_or_create_folder_existing_folder_returned():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    existing = {"id": "existing-id", "name": "existing", "folder": {}}
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": [existing]}
    client._session.get.return_value = get_resp

    result = client._get_or_create_folder("root", "existing")

    assert result is existing
    client._session.post.assert_not_called()


def test_get_or_create_folder_existing_folder_wrong_type_skipped():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    file_item = {"id": "file-id", "name": "existing", "file": {}}
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": [file_item]}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-id", "name": "existing", "folder": {}}
    client._session.post.return_value = post_resp

    result = client._get_or_create_folder("root", "existing")

    assert result == {"id": "new-id", "name": "existing", "folder": {}}
    client._session.post.assert_called_once()


def test_get_or_create_folder_get_not_ok_creates():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=404)
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_CREATED)
    post_resp.json.return_value = {"id": "new-id", "name": "new", "folder": {}}
    client._session.post.return_value = post_resp

    result = client._get_or_create_folder("root", "new")

    assert result == {"id": "new-id", "name": "new", "folder": {}}
    client._session.post.assert_called_once()


def test_get_or_create_folder_create_ok_returns_json():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=HTTP_OK)
    post_resp.json.return_value = {"id": "ok-id", "name": "ok", "folder": {}}
    client._session.post.return_value = post_resp

    result = client._get_or_create_folder("root", "ok")

    assert result == {"id": "ok-id", "name": "ok", "folder": {}}


def test_get_or_create_folder_create_failure_raises():
    client = _make_client()
    del client._get_or_create_folder
    client._session = MagicMock()
    get_resp = MagicMock(status_code=HTTP_OK)
    get_resp.json.return_value = {"value": []}
    client._session.get.return_value = get_resp
    post_resp = MagicMock(status_code=500)
    post_resp.text = "boom"
    client._session.post.return_value = post_resp

    with pytest.raises(RuntimeError, match="Failed to create folder"):
        client._get_or_create_folder("root", "new")


# ---------- _run_command ----------


def test_run_command_login():
    client = MagicMock()
    args = SimpleNamespace(command="login", token_file="token.json")
    assert _run_command(client, args) == 0
    client.first_login.assert_called_once_with("token.json")


def test_run_command_sync_down_success():
    client = MagicMock()
    client.sync_library_to_local.return_value = True
    args = SimpleNamespace(
        command="sync-down",
        remote_path="remote",
        local_folder="local",
        document_library_id="lib",
    )
    assert _run_command(client, args) == 0
    client.sync_library_to_local.assert_called_once_with("remote", "local", "lib")


def test_run_command_sync_down_failure():
    client = MagicMock()
    client.sync_library_to_local.return_value = False
    args = SimpleNamespace(
        command="sync-down",
        remote_path="remote",
        local_folder="local",
        document_library_id="lib",
    )
    assert _run_command(client, args) == 1


def test_run_command_sync_up_success():
    client = MagicMock()
    client.sync_local_to_library.return_value = True
    args = SimpleNamespace(
        command="sync-up",
        local_folder="local",
        remote_path="remote",
        document_library_id="lib",
        delete_remote_only=True,
    )
    assert _run_command(client, args) == 0
    client.sync_local_to_library.assert_called_once_with("local", "remote", "lib", delete_remote_only=True)


def test_run_command_sync_up_failure():
    client = MagicMock()
    client.sync_local_to_library.return_value = False
    args = SimpleNamespace(
        command="sync-up",
        local_folder="local",
        remote_path="remote",
        document_library_id="lib",
        delete_remote_only=False,
    )
    assert _run_command(client, args) == 1


def test_run_command_upload_success():
    client = MagicMock()
    client.upload_folder_to_library.return_value = True
    args = SimpleNamespace(
        command="upload",
        local_folder="local",
        document_library_id="lib",
        extensions=".xlsx,.docx",
    )
    assert _run_command(client, args) == 0
    client.upload_folder_to_library.assert_called_once_with("local", "lib", (".xlsx", ".docx"))


def test_run_command_upload_failure():
    client = MagicMock()
    client.upload_folder_to_library.return_value = False
    args = SimpleNamespace(
        command="upload",
        local_folder="local",
        document_library_id="lib",
        extensions=".xlsx",
    )
    assert _run_command(client, args) == 1


def test_run_command_unknown_command_returns_one():
    client = MagicMock()
    args = SimpleNamespace(command="bogus")
    assert _run_command(client, args) == 1
    client.first_login.assert_not_called()
    client.sync_library_to_local.assert_not_called()
    client.sync_local_to_library.assert_not_called()
    client.upload_folder_to_library.assert_not_called()
