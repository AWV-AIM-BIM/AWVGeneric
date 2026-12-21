from datetime import datetime
from unittest.mock import MagicMock

from API.clients.davie.client import (
    _can_continue_polling_on_runtime_error,
    _check_final_poll_result,
    _format_available_resumable,
    _handle_runtime_error_on_finalize,
    _is_already_finalized,
    _is_terminal_entry,
    _is_valid_finalization_status,
    _log_failure_warning,
    _matches_identifier,
    _raise_if_terminal_not_failed,
    _status_str,
    _should_call_finalize,
    DavieClient,
    ResumableEntry,
)
from API.clients.davie.davie_domain import Aanlevering
from API.clients.davie.enums import (
    AanleveringStatus,
    AanleveringSubstatus,
    ExportType,
)
from API.clients.davie.exceptions import (
    ProcessingFailedError,
    TerminalAanleveringError,
    UnexpectedFinalStateError,
)
from API.clients.davie.persistence import AanleveringEntry, DictBackend


def _make_client():
    """Build a DavieClient with an in-memory DictBackend and a mock rest_client."""
    client = DavieClient.__new__(DavieClient)
    client.persistence = DictBackend()
    client.rest_client = MagicMock()
    return client


class TestIsTerminalEntry:
    def test_terminal_status_geannuleerd(self):
        assert _is_terminal_entry(AanleveringStatus.GEANNULEERD, None) is True

    def test_terminal_status_vervalle(self):
        assert _is_terminal_entry(AanleveringStatus.VERVALLEN, None) is True

    def test_terminal_substatus_aangeboden(self):
        assert _is_terminal_entry(None, AanleveringSubstatus.AANGEBODEN) is True

    def test_terminal_substatus_goedgekeurd(self):
        assert _is_terminal_entry(None, AanleveringSubstatus.GOEDGEKEURD) is True

    def test_terminal_substatus_gefald(self):
        assert _is_terminal_entry(None, AanleveringSubstatus.GEFAALD) is True

    def test_terminal_substatus_afgekeurd(self):
        assert _is_terminal_entry(None, AanleveringSubstatus.AFGEKEURD) is True

    def test_terminal_substatus_opgeschort(self):
        assert _is_terminal_entry(None, AanleveringSubstatus.OPGESCHORT) is True

    def test_non_terminal(self):
        assert _is_terminal_entry(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND) is False

    def test_none_none(self):
        assert _is_terminal_entry(None, None) is False


class TestIsAlreadyFinalized:
    def test_true(self):
        assert _is_already_finalized(AanleveringStatus.DATA_AANGELEVERD, AanleveringSubstatus.AANGEBODEN) is True

    def test_false_wrong_status(self):
        assert _is_already_finalized(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.AANGEBODEN) is False

    def test_false_wrong_substatus(self):
        assert _is_already_finalized(AanleveringStatus.DATA_AANGELEVERD, AanleveringSubstatus.LOPEND) is False

    def test_none_none(self):
        assert _is_already_finalized(None, None) is False


class TestIsValidFinalizationStatus:
    @staticmethod
    def _cases():
        return [
            (AanleveringStatus.DATA_AANGELEVERD, True),
            (AanleveringStatus.IN_OPMAAK, True),
            (AanleveringStatus.DATA_AANGEVRAAGD, True),
            (AanleveringStatus.GEANNULEERD, False),
            (None, False),
        ]

    def test_valid_statuses(self):
        for status, expected in self._cases():
            assert _is_valid_finalization_status(status) is expected


class TestShouldCallFinalize:
    def test_in_opmaak_pending(self):
        assert _should_call_finalize(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND) is True

    def test_data_aangeleverd_pending(self):
        assert _should_call_finalize(AanleveringStatus.DATA_AANGELEVERD, AanleveringSubstatus.LOPEND) is True

    def test_data_aangevraagd_pending(self):
        assert _should_call_finalize(AanleveringStatus.DATA_AANGEVRAAGD, AanleveringSubstatus.LOPEND) is True

    def test_in_opmaak_failure(self):
        assert _should_call_finalize(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.GEFAALD) is True

    def test_in_opmaak_beschikbaar(self):
        assert _should_call_finalize(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.BESCHIKBAAR) is True

    def test_wrong_status(self):
        assert _should_call_finalize(AanleveringStatus.GEANNULEERD, AanleveringSubstatus.LOPEND) is False

    def test_none_none(self):
        assert _should_call_finalize(None, None) is False


class TestCanContinuePollingOnRuntimeError:
    def test_finaliseerbaar_resumable_pending(self):
        assert (
            _can_continue_polling_on_runtime_error(
                "finaliseerbaar", AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND
            )
            is True
        )

    def test_niet_toegelaten_resumable_pending(self):
        assert (
            _can_continue_polling_on_runtime_error(
                "niet toegelaten", AanleveringStatus.DATA_AANGEVRAAGD, AanleveringSubstatus.LOPEND
            )
            is True
        )

    def test_403_resumable_pending(self):
        assert (
            _can_continue_polling_on_runtime_error("403", AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND)
            is True
        )

    def test_other_msg(self):
        assert (
            _can_continue_polling_on_runtime_error(
                "something else", AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND
            )
            is False
        )

    def test_not_resumable_status(self):
        assert (
            _can_continue_polling_on_runtime_error(
                "finaliseerbaar", AanleveringStatus.GEANNULEERD, AanleveringSubstatus.LOPEND
            )
            is False
        )

    def test_not_pending_substatus(self):
        assert (
            _can_continue_polling_on_runtime_error(
                "finaliseerbaar", AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.AANGEBODEN
            )
            is False
        )


class TestIsAsIsAvailable:
    def test_true_beschikbaar(self):
        client = _make_client()
        assert client._is_as_is_available({"substatus": AanleveringSubstatus.BESCHIKBAAR}) is True

    def test_false_other_substatus(self):
        client = _make_client()
        assert client._is_as_is_available({"substatus": AanleveringSubstatus.LOPEND}) is False

    def test_false_none(self):
        client = _make_client()
        assert client._is_as_is_available({"substatus": None}) is False


class TestStatusStr:
    def test_enum(self):
        assert _status_str(AanleveringStatus.IN_OPMAAK) == "IN_OPMAAK"

    def test_substatus_enum(self):
        assert _status_str(AanleveringSubstatus.LOPEND) == "LOPEND"

    def test_none(self):
        assert _status_str(None) == "UNKNOWN"


class TestFormatAvailableResumable:
    def test_empty(self):
        assert _format_available_resumable([]) == "geen"

    def test_single(self):
        entries: list[ResumableEntry] = [
            {
                "id": "1",
                "created": datetime.now(),
                "updated": datetime.now(),
                "nummer": "DA-1",
                "status": None,
                "substatus": None,
                "as_is_aanvraag": None,
                "restartable": False,
            }
        ]
        assert _format_available_resumable(entries) == "DA-1 (1)"

    def test_with_restartable(self):
        entries: list[ResumableEntry] = [
            {
                "id": "2",
                "created": datetime.now(),
                "updated": datetime.now(),
                "nummer": None,
                "status": None,
                "substatus": None,
                "as_is_aanvraag": None,
                "restartable": True,
            }
        ]
        assert _format_available_resumable(entries) == "2 (2) [gefaald]"


class TestMatchesIdentifier:
    def test_matches_id(self):
        entry: ResumableEntry = {
            "id": "abc",
            "created": datetime.now(),
            "updated": datetime.now(),
            "nummer": "DA-1",
            "status": None,
            "substatus": None,
            "as_is_aanvraag": None,
            "restartable": False,
        }
        assert _matches_identifier(entry, "abc") is True

    def test_matches_nummer(self):
        entry: ResumableEntry = {
            "id": "abc",
            "created": datetime.now(),
            "updated": datetime.now(),
            "nummer": "DA-1",
            "status": None,
            "substatus": None,
            "as_is_aanvraag": None,
            "restartable": False,
        }
        assert _matches_identifier(entry, "DA-1") is True

    def test_no_match(self):
        entry: ResumableEntry = {
            "id": "abc",
            "created": datetime.now(),
            "updated": datetime.now(),
            "nummer": "DA-1",
            "status": None,
            "substatus": None,
            "as_is_aanvraag": None,
            "restartable": False,
        }
        assert _matches_identifier(entry, "xyz") is False


class TestLogFailureWarning:
    def test_logs_warning(self, caplog):
        aanlevering = Aanlevering(
            id="test-id",
            nummer="DA-123",
            substatus=AanleveringSubstatus.GEFAALD,
        )
        with caplog.at_level("WARNING"):
            _log_failure_warning(aanlevering)
        assert "DA-123" in caplog.text
        assert "GEFAALD" in caplog.text


class TestRaiseIfTerminalNotFailed:
    def test_raises_when_terminal_and_not_failed(self):
        try:
            _raise_if_terminal_not_failed(
                "test-id",
                Aanlevering(id="x", status=AanleveringStatus.GEANNULEERD, substatus=None),
                is_failed=False,
            )
            assert False, "Expected TerminalAanleveringError"
        except TerminalAanleveringError:
            pass

    def test_no_raise_when_terminal_and_failed(self):
        _raise_if_terminal_not_failed(
            "test-id",
            Aanlevering(id="x", status=AanleveringStatus.GEANNULEERD, substatus=AanleveringSubstatus.GEFAALD),
            is_failed=True,
        )

    def test_no_raise_when_not_terminal(self):
        _raise_if_terminal_not_failed(
            "test-id",
            Aanlevering(id="x", status=AanleveringStatus.IN_OPMAAK, substatus=AanleveringSubstatus.LOPEND),
            is_failed=False,
        )


class TestSaveToPersistence:
    def test_saves_and_prunes(self):
        client = _make_client()

        client._save_to_persistence(
            id="test-1",
            status=AanleveringStatus.IN_OPMAAK,
            nummer="DA-1",
        )

        entry = client.persistence.get("test-1")
        assert entry is not None
        assert entry.status == AanleveringStatus.IN_OPMAAK
        assert entry.nummer == "DA-1"

    def test_creates_new_entry_when_missing(self):
        client = _make_client()

        client._save_to_persistence(id="new-id", nummer="DA-99")

        entry = client.persistence.get("new-id")
        assert entry is not None
        assert entry.nummer == "DA-99"
        assert entry.id == "new-id"

    def test_applies_optional_fields(self):
        client = _make_client()

        client._save_to_persistence(
            id="test-2",
            substatus=AanleveringSubstatus.LOPEND,
            as_is_aanvraag=ExportType.JSON,
        )

        entry = client.persistence.get("test-2")
        assert entry.substatus == AanleveringSubstatus.LOPEND
        assert entry.as_is_aanvraag == ExportType.JSON


class TestGetOrCreateEntry:
    def test_creates_when_missing(self):
        client = _make_client()

        entry = client._get_or_create_entry("new-id")
        assert entry.id == "new-id"
        assert entry.created is not None
        assert entry.updated is not None

    def test_returns_existing(self):
        client = _make_client()

        existing = AanleveringEntry(id="existing-id", created=datetime.now(), updated=datetime.now())
        client.persistence.save(existing)

        entry = client._get_or_create_entry("existing-id")
        assert entry.id == "existing-id"


class TestApplyOptionalFields:
    def test_sets_fields(self):
        client = _make_client()
        entry = AanleveringEntry(id="x", created=datetime.now(), updated=datetime.now())

        client._apply_optional_fields(
            entry,
            nummer="DA-1",
            status=AanleveringStatus.IN_OPMAAK,
            substatus=None,
            as_is_aanvraag=None,
        )
        assert entry.nummer == "DA-1"
        assert entry.status == AanleveringStatus.IN_OPMAAK

    def test_skips_none_values(self):
        client = _make_client()
        entry = AanleveringEntry(id="x", created=datetime.now(), updated=datetime.now())
        original_status = entry.status
        client._apply_optional_fields(entry, status=None)
        assert entry.status == original_status


class TestBuildEntryDict:
    def test_from_entry(self):
        client = _make_client()
        entry = AanleveringEntry(
            id="1",
            created=datetime.now(),
            updated=datetime.now(),
            nummer="DA-1",
            status=AanleveringStatus.IN_OPMAAK,
            substatus=AanleveringSubstatus.LOPEND,
            as_is_aanvraag=ExportType.JSON,
        )
        result = client._build_entry_dict("1", entry)
        assert result["id"] == "1"
        assert result["nummer"] == "DA-1"
        assert result["status"] == AanleveringStatus.IN_OPMAAK

    def test_from_none(self):
        client = _make_client()
        result = client._build_entry_dict("missing-id", None)
        assert result["id"] == "missing-id"
        assert result["status"] is None
        assert result["substatus"] is None


class TestRefreshEntryDict:
    def test_refreshes_from_backend(self):
        client = _make_client()
        entry_dict = {"nummer": "old", "status": None, "substatus": None}

        client.persistence.save(
            AanleveringEntry(
                id="1",
                created=datetime.now(),
                updated=datetime.now(),
                nummer="DA-REFRESH",
                status=AanleveringStatus.DATA_AANGELEVERD,
            )
        )

        result = client._refresh_entry_dict(entry_dict, "1")
        assert result == "DA-REFRESH"
        assert entry_dict["status"] == AanleveringStatus.DATA_AANGELEVERD


class TestReportProgress:
    def test_calls_callback(self):
        client = _make_client()
        calls = []
        callback = lambda s, ss, e: calls.append((s, ss, e))

        entry_dict = {
            "status": AanleveringStatus.IN_OPMAAK,
            "substatus": AanleveringSubstatus.LOPEND,
        }
        client._report_progress(entry_dict, 42, callback)
        assert calls == [(AanleveringStatus.IN_OPMAAK, AanleveringSubstatus.LOPEND, 42)]

    def test_no_callback(self):
        client = _make_client()
        entry_dict = {"status": AanleveringStatus.IN_OPMAAK, "substatus": AanleveringSubstatus.LOPEND}
        client._report_progress(entry_dict, 42, None)

    def test_skips_non_enum_status(self):
        client = _make_client()
        calls = []
        callback = lambda s, ss, e: calls.append((s, ss, e))
        entry_dict = {"status": "not-an-enum", "substatus": None}
        client._report_progress(entry_dict, 1, callback)
        assert calls == [(None, None, 1)]


class TestCheckFinalPollResult:
    def test_raises_processing_failed(self):
        try:
            _check_final_poll_result(
                {"substatus": AanleveringSubstatus.GEFAALD, "status": AanleveringStatus.IN_OPMAAK, "nummer": "DA-1"},
                "test-id",
            )
            assert False, "Expected ProcessingFailedError"
        except ProcessingFailedError:
            pass

    def test_raises_unexpected_final_state(self):
        try:
            _check_final_poll_result(
                {"substatus": AanleveringSubstatus.LOPEND, "status": AanleveringStatus.IN_OPMAAK, "nummer": "DA-1"},
                "test-id",
            )
            assert False, "Expected UnexpectedFinalStateError"
        except UnexpectedFinalStateError:
            pass

    def test_no_raise_on_success(self):
        _check_final_poll_result(
            {"substatus": AanleveringSubstatus.BESCHIKBAAR, "status": AanleveringStatus.IN_OPMAAK, "nummer": "DA-1"},
            "test-id",
        )


class TestHandleRuntimeErrorOnFinalize:
    def test_continues_on_finaliseerbaar(self):
        track_called = []
        get_called = []

        def track(id):
            track_called.append(id)

        def get(id):
            get_called.append(id)
            return AanleveringEntry(
                id="1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.IN_OPMAAK,
                substatus=AanleveringSubstatus.LOPEND,
            )

        result = _handle_runtime_error_on_finalize("test-id", RuntimeError("finaliseerbaar"), track, get)
        assert result is True
        assert track_called == ["test-id"]
        assert get_called == ["test-id"]

    def test_returns_false_on_non_finaliseerbaar(self):
        def track(_id):
            pass

        def get(_id):
            return AanleveringEntry(
                id="1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.IN_OPMAAK,
                substatus=AanleveringSubstatus.LOPEND,
            )

        result = _handle_runtime_error_on_finalize("test-id", RuntimeError("other error"), track, get)
        assert result is False

    def test_returns_false_when_no_refreshed_entry(self):
        def track(_id):
            pass

        def get(_id):
            return None

        result = _handle_runtime_error_on_finalize("test-id", RuntimeError("finaliseerbaar"), track, get)
        assert result is False
