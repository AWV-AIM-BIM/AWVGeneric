from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from API.clients.davie.client import DavieClient, ResumableAanlevering
from API.clients.davie.davie_domain import (
    Aanlevering,
    AanleveringCreatieControlefiche,
    AanleveringCreatieMedewerker,
    AanleveringCreatieOpdrachtnemer,
    AsIsAanvraagCreatie,
)
from API.clients.davie.enums import (
    AanleveringStatus,
    AanleveringSubstatus,
    ExportType,
)
from API.clients.davie.exceptions import (
    InvalidFinalizationStatusError,
    NoResumableAanleveringError,
    PersistenceEntryNotFoundError,
    TerminalAanleveringError,
    UploadFileNotFoundError,
)
from API.clients.davie.persistence import AanleveringEntry, DictBackend


def _make_client():
    client = DavieClient.__new__(DavieClient)
    client.persistence = DictBackend()
    client.rest_client = MagicMock()
    return client


def _aanlevering(
    id="id-1",
    nummer="DA-1",
    status=AanleveringStatus.IN_OPMAAK,
    substatus=AanleveringSubstatus.LOPEND,
):
    return Aanlevering(id=id, nummer=nummer, status=status, substatus=substatus)


# ---------- create_aanlevering_* ----------


class TestCreateAanlevering:
    def test_employee_delegates_to_create(self):
        client = _make_client()
        client._create_aanlevering = MagicMock(return_value=_aanlevering())
        creatie = AanleveringCreatieMedewerker(
            verificatorId="v", referentie="ref", besteknummer="bk", dossiernummer="ds"
        )
        result = client.create_aanlevering_employee(creatie)
        client._create_aanlevering.assert_called_once_with(creatie)
        assert result == _aanlevering()

    def test_controlefiche_builds_creatie_and_delegates(self):
        client = _make_client()
        client._create_aanlevering = MagicMock(return_value=_aanlevering())
        result = client.create_aanlevering_controlefiche(referentie="ref", ondernemingsnummer="on", besteknummer="bk")
        client._create_aanlevering.assert_called_once()
        creatie = client._create_aanlevering.call_args[0][0]
        assert isinstance(creatie, AanleveringCreatieControlefiche)
        assert creatie.referentie == "ref"
        assert result == _aanlevering()

    def test_opdrachtnemer_delegates_to_create(self):
        client = _make_client()
        client._create_aanlevering = MagicMock(return_value=_aanlevering())
        creatie = AanleveringCreatieOpdrachtnemer(
            ondernemingsnummer="on", besteknummer="bk", dossiernummer="ds", referentie="ref"
        )
        result = client.create_aanlevering(creatie)
        client._create_aanlevering.assert_called_once_with(creatie)
        assert result == _aanlevering()


class TestCreateAanleveringInternals:
    def test_create_tracks_and_returns(self):
        client = _make_client()
        client._track_aanlevering = MagicMock()
        client.rest_client.create_aanlevering.return_value = _aanlevering()
        creatie = AanleveringCreatieOpdrachtnemer(
            ondernemingsnummer="on", besteknummer="bk", dossiernummer="ds", referentie="ref"
        )
        result = client._create_aanlevering(creatie)
        client.rest_client.create_aanlevering.assert_called_once_with(creatie)
        client._track_aanlevering.assert_called_once_with(result)
        assert result == _aanlevering()

    def test_create_aanvraag_as_is_tracks(self):
        client = _make_client()
        client._track_as_is_aanvraag = MagicMock()
        client.rest_client.create_aanvraag_as_is.return_value = MagicMock()
        creatie = AsIsAanvraagCreatie(exportType=ExportType.XLSX)
        result = client.create_aanvraag_as_is("id-1", creatie)
        client.rest_client.create_aanvraag_as_is.assert_called_once_with("id-1", creatie)
        client._track_as_is_aanvraag.assert_called_once_with("id-1", ExportType.XLSX)
        assert result is not None


# ---------- get / track ----------


class TestGetAndTrack:
    def test_get_aanlevering_delegates(self):
        client = _make_client()
        client.rest_client.get_aanlevering.return_value = _aanlevering()
        assert client.get_aanlevering("id-1") == _aanlevering()
        client.rest_client.get_aanlevering.assert_called_once_with(id="id-1")

    def test_track_aanlevering_by_id_gets_and_tracks(self):
        client = _make_client()
        client.get_aanlevering = MagicMock(return_value=_aanlevering())
        client._track_aanlevering = MagicMock()
        client.track_aanlevering_by_id("id-1")
        client.get_aanlevering.assert_called_once_with(id="id-1")
        client._track_aanlevering.assert_called_once()


# ---------- list / get_resumable ----------


class TestListResumable:
    def test_returns_entries(self):
        client = _make_client()
        client.persistence.list_resumable = MagicMock(return_value=[])
        assert client.list_resumable_aanleveringen() == []
        client.persistence.list_resumable.assert_called_once()

    def test_filters_terminal_non_failed(self):
        client = _make_client()
        entry = AanleveringEntry(
            id="t",
            created=datetime.now(),
            updated=datetime.now(),
            status=AanleveringStatus.GEANNULEERD,
            substatus=None,
        )
        client.persistence.list_resumable = MagicMock(return_value=[entry])
        assert client.list_resumable_aanleveringen() == []


class TestGetResumableAanlevering:
    def test_by_id(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": None,
                    "status": None,
                    "substatus": None,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.get_aanlevering = MagicMock(return_value=_aanlevering())
        client._track_aanlevering = MagicMock()
        result = client.get_resumable_aanlevering("id-1")
        assert isinstance(result, ResumableAanlevering)

    def test_by_nummer(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": "DA-1",
                    "status": None,
                    "substatus": None,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.get_aanlevering = MagicMock(return_value=_aanlevering())
        client._track_aanlevering = MagicMock()
        result = client.get_resumable_aanlevering("DA-1")
        assert isinstance(result, ResumableAanlevering)

    def test_raises_when_none(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(return_value=[])
        with pytest.raises(NoResumableAanleveringError):
            client.get_resumable_aanlevering("missing")

    def test_raises_terminal_not_failed(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": None,
                    "status": None,
                    "substatus": None,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.get_aanlevering = MagicMock(
            return_value=Aanlevering(id="id-1", status=AanleveringStatus.GEANNULEERD, substatus=None)
        )
        client._track_aanlevering = MagicMock()
        with pytest.raises(TerminalAanleveringError):
            client.get_resumable_aanlevering("id-1")


# ---------- resume_latest ----------


class TestResumeLatest:
    def test_raises_when_empty(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(return_value=[])
        with pytest.raises(NoResumableAanleveringError):
            client.resume_latest_aanlevering()

    def test_terminal_raises(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": None,
                    "status": AanleveringStatus.GEANNULEERD,
                    "substatus": None,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.track_aanlevering_by_id = MagicMock()
        with pytest.raises(TerminalAanleveringError):
            client.resume_latest_aanlevering()

    def test_data_aangevraagd_downloads(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": None,
                    "status": AanleveringStatus.DATA_AANGEVRAAGD,
                    "substatus": None,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(return_value=None)
        client.wait_and_download_as_is_result = MagicMock(return_value=Path("/out/x.json"))
        assert client.resume_latest_aanlevering() is True

    def test_other_status_finalizes(self):
        client = _make_client()
        client.list_resumable_aanleveringen = MagicMock(
            return_value=[
                {
                    "id": "id-1",
                    "created": datetime.now(),
                    "updated": datetime.now(),
                    "nummer": None,
                    "status": AanleveringStatus.IN_OPMAAK,
                    "substatus": AanleveringSubstatus.LOPEND,
                    "as_is_aanvraag": None,
                    "restartable": False,
                }
            ]
        )
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(return_value=None)
        client.finalize_and_wait = MagicMock(return_value=True)
        assert client.resume_latest_aanlevering() is True


# ---------- upload / as-is ----------


class TestUploadFile:
    def test_not_found_raises(self, tmp_path):
        client = _make_client()
        with pytest.raises(UploadFileNotFoundError):
            client.upload_file("id-1", tmp_path / "missing.xlsx")

    def test_delegates_to_rest(self, tmp_path):
        client = _make_client()
        f = tmp_path / "f.xlsx"
        f.write_bytes(b"x")
        client.upload_file("id-1", f)
        client.rest_client.upload_file.assert_called_once_with(id="id-1", file_path=f)


class TestWaitAndDownloadAsIs:
    def test_default_dir_is_cwd(self):
        client = _make_client()
        client._poll_until_done = MagicMock(
            return_value={
                "substatus": AanleveringSubstatus.BESCHIKBAAR,
                "status": AanleveringStatus.IN_OPMAAK,
                "nummer": "DA-1",
            }
        )
        client.rest_client.download_as_is_result = MagicMock()
        with patch("API.clients.davie.client.Path.cwd", return_value=Path("/cwd")):
            result = client.wait_and_download_as_is_result("id-1")
        assert result == Path("/cwd/DA-1.json")

    def test_not_available_returns_none(self):
        client = _make_client()
        client._poll_until_done = MagicMock(
            return_value={"substatus": AanleveringSubstatus.LOPEND, "status": AanleveringStatus.IN_OPMAAK}
        )
        assert client.wait_and_download_as_is_result("id-1") is None

    def test_exception_returns_none(self):
        client = _make_client()
        client._poll_until_done = MagicMock(side_effect=RuntimeError("boom"))
        assert client.wait_and_download_as_is_result("id-1") is None


class TestEnsureDirPath:
    def test_none_returns_cwd(self):
        client = _make_client()
        with patch("API.clients.davie.client.Path.cwd", return_value=Path("/cwd")):
            assert client._ensure_dir_path(None) == Path("/cwd")

    def test_given_returns_same(self):
        client = _make_client()
        p = Path("/some/dir")
        assert client._ensure_dir_path(p) is p


# ---------- finalize_and_wait ----------


class TestFinalizeAndWait:
    def test_already_finalized_returns_true(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(
            return_value=AanleveringEntry(
                id="id-1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.DATA_AANGELEVERD,
                substatus=AanleveringSubstatus.AANGEBODEN,
            )
        )
        assert client.finalize_and_wait("id-1") is True
        client.rest_client.finalize.assert_not_called()

    def test_invalid_status_raises(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(
            return_value=AanleveringEntry(
                id="id-1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.GEANNULEERD,
                substatus=None,
            )
        )
        with pytest.raises(InvalidFinalizationStatusError):
            client.finalize_and_wait("id-1")

    def test_missing_entry_raises(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(return_value=None)
        with pytest.raises(PersistenceEntryNotFoundError):
            client.finalize_and_wait("id-1")

    def test_calls_finalize_and_polls(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        entry = AanleveringEntry(
            id="id-1",
            created=datetime.now(),
            updated=datetime.now(),
            status=AanleveringStatus.IN_OPMAAK,
            substatus=AanleveringSubstatus.LOPEND,
        )
        client.persistence.get = MagicMock(return_value=entry)
        client._poll_until_done = MagicMock(
            return_value={
                "substatus": AanleveringSubstatus.BESCHIKBAAR,
                "status": AanleveringStatus.IN_OPMAAK,
                "nummer": "DA-1",
            }
        )
        assert client.finalize_and_wait("id-1") is True
        client.rest_client.finalize.assert_called_once_with(id="id-1")
        client._poll_until_done.assert_called_once()


# ---------- delete / downloads ----------


class TestDeleteAndDownloads:
    def test_delete_file(self):
        client = _make_client()
        client.delete_file("id-1", "bestand-1")
        client.rest_client.delete_file.assert_called_once_with(aanlevering_id="id-1", bestand_id="bestand-1")

    def test_download_methods_delegate(self):
        client = _make_client()
        dir_path = Path("/d")
        client.download_as_is_errors("id-1", "f.txt", dir_path)
        client.rest_client.download_as_is_errors.assert_called_once_with(
            aanlevering_id="id-1", file_name="f.txt", dir_path=dir_path
        )
        client.download_doorstromingfouten("id-1", "f.txt", dir_path)
        client.download_doorstroming_id_mapping("id-1", "f.txt", dir_path)
        client.download_doorstroming_statistieken("id-1", "f.txt", dir_path)
        client.download_genegeerde_data("id-1", "f.txt", dir_path)
        client.download_validatiefouten("id-1", "f.txt", dir_path)
        client.download_verificatierapport("id-1", "f.txt", dir_path)


class TestLosseValidatie:
    def test_get_losse_validatie(self):
        client = _make_client()
        client.get_losse_validatie("id-1")
        client.rest_client.get_losse_validatie.assert_called_once_with(id="id-1")

    def test_list_losse_validatie_bestanden(self):
        client = _make_client()
        client.list_losse_validatie_bestanden("id-1", from_=0, size=50)
        client.rest_client.list_losse_validatie_bestanden.assert_called_once_with(id="id-1", from_=0, size=50)

    def test_close(self):
        client = _make_client()
        client.persistence.close = MagicMock()
        client.close()
        client.persistence.close.assert_called_once()


# ---------- ResumableAanlevering ----------


class TestResumableAanlevering:
    def test_upload_file(self):
        client = _make_client()
        client.upload_file = MagicMock()
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering())
        wrapper.upload_file(Path("/f.xlsx"))
        client.upload_file.assert_called_once_with(id="id-1", file_path=Path("/f.xlsx"))

    def test_finalize_and_wait_delegates(self):
        client = _make_client()
        client.finalize_and_wait = MagicMock(return_value=True)
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering())
        assert wrapper.finalize_and_wait() is True
        client.finalize_and_wait.assert_called_once_with(id="id-1", interval=10, on_progress=None)

    def test_wait_and_download_as_is_result_delegates(self):
        client = _make_client()
        client.wait_and_download_as_is_result = MagicMock(return_value=Path("/out/x.json"))
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering())
        assert wrapper.wait_and_download_as_is_result() == Path("/out/x.json")
        client.wait_and_download_as_is_result.assert_called_once_with(
            aanlevering_id="id-1", interval=10, dir_path=None, on_progress=None
        )

    def test_refresh(self):
        client = _make_client()
        client.get_aanlevering = MagicMock(return_value=_aanlevering(id="id-2"))
        client._track_aanlevering = MagicMock()
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering())
        result = wrapper.refresh()
        assert result is wrapper
        assert wrapper.aanlevering.id == "id-2"
        client._track_aanlevering.assert_called_once()

    def test_is_restartable(self):
        client = _make_client()
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering(substatus=AanleveringSubstatus.GEFAALD))
        assert wrapper.is_restartable is True
        wrapper2 = ResumableAanlevering(client=client, aanlevering=_aanlevering(substatus=AanleveringSubstatus.LOPEND))
        assert wrapper2.is_restartable is False

    def test_getattr_delegates(self):
        client = _make_client()
        wrapper = ResumableAanlevering(client=client, aanlevering=_aanlevering(nummer="DA-9"))
        assert wrapper.nummer == "DA-9"


class TestPollUntilDone:
    def test_polls_until_non_pending(self):
        client = _make_client()
        client.persistence.get = MagicMock(return_value=None)
        client._build_entry_dict = MagicMock(return_value={"nummer": "DA-1", "substatus": None, "status": None})
        calls = []

        def fake_refresh(entry_dict, _id):
            calls.append(entry_dict)
            if len(calls) == 1:
                entry_dict["substatus"] = AanleveringSubstatus.LOPEND
            else:
                entry_dict["substatus"] = AanleveringSubstatus.BESCHIKBAAR
            return "DA-1"

        client._refresh_entry_dict = MagicMock(side_effect=fake_refresh)
        progress = []
        client._report_progress = MagicMock(side_effect=lambda d, e, cb: progress.append((d.get("substatus"), e)))
        with (
            patch("API.clients.davie.client.time.monotonic", side_effect=[100, 120, 130]),
            patch("API.clients.davie.client.time.sleep") as sleep,
        ):
            result = client._poll_until_done("id-1", interval=10)
        assert result["substatus"] == AanleveringSubstatus.BESCHIKBAAR
        assert client._refresh_entry_dict.call_count == 2
        assert client._report_progress.call_count == 2
        sleep.assert_called_once_with(10)


class TestFinalizeRuntimeError:
    def test_non_continuable_error_re_raises(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(
            return_value=AanleveringEntry(
                id="id-1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.IN_OPMAAK,
                substatus=AanleveringSubstatus.LOPEND,
            )
        )
        client.rest_client.finalize = MagicMock(side_effect=RuntimeError("other error"))
        with patch("API.clients.davie.client._handle_runtime_error_on_finalize", return_value=False):
            with pytest.raises(RuntimeError, match="other error"):
                client.finalize_and_wait("id-1")

    def test_continuable_error_swallowed(self):
        client = _make_client()
        client.track_aanlevering_by_id = MagicMock()
        client.persistence.get = MagicMock(
            return_value=AanleveringEntry(
                id="id-1",
                created=datetime.now(),
                updated=datetime.now(),
                status=AanleveringStatus.IN_OPMAAK,
                substatus=AanleveringSubstatus.LOPEND,
            )
        )
        client.rest_client.finalize = MagicMock(side_effect=RuntimeError("finaliseerbaar"))
        client._poll_until_done = MagicMock(
            return_value={
                "substatus": AanleveringSubstatus.BESCHIKBAAR,
                "status": AanleveringStatus.IN_OPMAAK,
                "nummer": "DA-1",
            }
        )
        with patch("API.clients.davie.client._handle_runtime_error_on_finalize", return_value=True):
            assert client.finalize_and_wait("id-1") is True
