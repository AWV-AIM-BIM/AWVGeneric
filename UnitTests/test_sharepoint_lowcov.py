import time
from types import SimpleNamespace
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
    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = []

    def get(self, url, headers=None, params=None):
        self.calls.append((url, headers, params))
        return self._responses.pop(0)

    def close(self):
        pass


def _make_client(session=None):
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
    client._session = session or _FakeSession([])  # type: ignore
    return client


# ---------- _is_http_retryable ----------


def test_is_http_retryable_timeout():
    client = _make_client()
    resp = _FakeResponse(408)
    assert client._is_http_retryable(resp) is True


def test_is_http_retryable_too_many_requests():
    client = _make_client()
    resp = _FakeResponse(429)
    assert client._is_http_retryable(resp) is True


def test_is_http_retryable_server_error_range():
    client = _make_client()
    for status in (500, 502, 503, 504):
        assert client._is_http_retryable(_FakeResponse(status)) is True


def test_is_http_retryable_not_retryable():
    client = _make_client()
    for status in (200, 201, 400, 401, 403, 404):
        assert client._is_http_retryable(_FakeResponse(status)) is False


def test_is_http_retryable_rate_limit_text():
    client = _make_client()
    resp = _FakeResponse(200, text="rate limit exceeded")
    assert client._is_http_retryable(resp) is True


def test_is_http_retryable_throttle_text():
    client = _make_client()
    resp = _FakeResponse(200, text="throttle")
    assert client._is_http_retryable(resp) is True


def test_is_http_retryable_attribute_error_swallowed():
    client = _make_client()
    resp = SimpleNamespace()
    assert client._is_http_retryable(resp) is False


# ---------- _list_children ----------


def test_list_children_root_single_page():
    client = _make_client()
    page = {"value": [{"name": "a.txt", "id": "1"}, {"name": "b.txt", "id": "2"}]}
    session = _FakeSession([_FakeResponse(HTTP_OK, page)])
    client._session = session
    items = list(client._list_children("root", "lib-id"))
    assert [i["name"] for i in items] == ["a.txt", "b.txt"]
    url, headers, params = session.calls[0]
    assert "drives/lib-id/root/children" in url
    assert params == {"$top": 200}


def test_list_children_non_root():
    client = _make_client()
    session = _FakeSession([_FakeResponse(HTTP_OK, {"value": []})])
    client._session = session
    list(client._list_children("folder-123", "lib-id"))
    url, _, _ = session.calls[0]
    assert "items/folder-123/children" in url


def test_list_children_pagination_follows_nextlink():
    client = _make_client()
    page1 = {
        "value": [{"name": "a.txt", "id": "1"}],
        "@odata.nextLink": "https://graph.microsoft.com/v1.0/drives/lib-id/items/root/children?skipToken=x",
    }
    page2 = {"value": [{"name": "b.txt", "id": "2"}]}
    session = _FakeSession([_FakeResponse(HTTP_OK, page1), _FakeResponse(HTTP_OK, page2)])
    client._session = session
    items = list(client._list_children("root", "lib-id", page_size=50))
    assert [i["name"] for i in items] == ["a.txt", "b.txt"]
    assert len(session.calls) == 2
    assert session.calls[1][2] is None


def test_list_children_raises_on_non_ok():
    client = _make_client()
    session = _FakeSession([_FakeResponse(500, text="boom")])
    client._session = session
    with pytest.raises(RuntimeError, match="Failed to list children"):
        list(client._list_children("root", "lib-id"))
