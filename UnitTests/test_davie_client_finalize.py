from unittest.mock import MagicMock, patch

from API.clients.davie.client import DavieClient
from API.clients.davie.exceptions import (
    InvalidFinalizationStatusError,
    PersistenceEntryNotFoundError,
)


def _make_client():
    client = DavieClient.__new__(DavieClient)
    client.track_aanlevering_by_id = MagicMock()
    client.persistence = MagicMock()
    client.rest_client = MagicMock()
    client._poll_until_done = MagicMock(return_value={})
    return client


def test_finalize_and_wait_entry_not_found_raises():
    client = _make_client()
    client.persistence.get.return_value = None
    try:
        client.finalize_and_wait("id-1")
    except PersistenceEntryNotFoundError:
        return
    raise AssertionError("Expected PersistenceEntryNotFoundError")


def test_finalize_and_wait_already_finalized_returns_true():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=True),
    ):
        result = client.finalize_and_wait("id-1")
        assert result is True
        client.rest_client.finalize.assert_not_called()
        client._poll_until_done.assert_not_called()


def test_finalize_and_wait_invalid_status_raises():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=False),
        patch("API.clients.davie.client._is_valid_finalization_status", return_value=False),
    ):
        try:
            client.finalize_and_wait("id-1")
        except InvalidFinalizationStatusError:
            return
    raise AssertionError("Expected InvalidFinalizationStatusError")


def test_finalize_and_wait_valid_status_skips_finalize_polls_returns_true():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    poll_result = {"status": "OK", "substatus": "AANGEBODEN", "nummer": "num-1"}
    client._poll_until_done.return_value = poll_result
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=False),
        patch("API.clients.davie.client._is_valid_finalization_status", return_value=True),
        patch("API.clients.davie.client._should_call_finalize", return_value=False),
        patch("API.clients.davie.client._check_final_poll_result") as mock_check,
    ):
        result = client.finalize_and_wait("id-1")
        assert result is True
        client.rest_client.finalize.assert_not_called()
        client._poll_until_done.assert_called_once()
        mock_check.assert_called_once_with(poll_result, "id-1")


def test_finalize_and_wait_should_call_finalize_success():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    client._poll_until_done.return_value = {"status": "OK"}
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=False),
        patch("API.clients.davie.client._is_valid_finalization_status", return_value=True),
        patch("API.clients.davie.client._should_call_finalize", return_value=True),
        patch("API.clients.davie.client._check_final_poll_result"),
    ):
        result = client.finalize_and_wait("id-1")
        assert result is True
        client.rest_client.finalize.assert_called_once_with(id="id-1")


def test_finalize_and_wait_should_call_finalize_runtime_error_handler_true():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    client._poll_until_done.return_value = {"status": "OK"}
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=False),
        patch("API.clients.davie.client._is_valid_finalization_status", return_value=True),
        patch("API.clients.davie.client._should_call_finalize", return_value=True),
        patch("API.clients.davie.client._handle_runtime_error_on_finalize", return_value=True),
        patch("API.clients.davie.client._check_final_poll_result"),
    ):
        client.rest_client.finalize = MagicMock(side_effect=RuntimeError("boom"))
        result = client.finalize_and_wait("id-1")
        assert result is True
        client.rest_client.finalize.assert_called_once_with(id="id-1")


def test_finalize_and_wait_should_call_finalize_runtime_error_handler_false_reraises():
    client = _make_client()
    entry = MagicMock()
    entry.status = MagicMock()
    entry.substatus = MagicMock()
    client.persistence.get.return_value = entry
    with (
        patch("API.clients.davie.client._is_already_finalized", return_value=False),
        patch("API.clients.davie.client._is_valid_finalization_status", return_value=True),
        patch("API.clients.davie.client._should_call_finalize", return_value=True),
        patch("API.clients.davie.client._handle_runtime_error_on_finalize", return_value=False),
    ):
        client.rest_client.finalize = MagicMock(side_effect=RuntimeError("boom"))
        try:
            client.finalize_and_wait("id-1")
        except RuntimeError:
            return
    raise AssertionError("Expected RuntimeError")
