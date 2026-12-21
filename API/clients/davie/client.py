import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional, TypedDict
from collections.abc import Callable

from API.auth.authenticator import AWVAppAuthenticator
from API.clients.davie.davie_domain import (
    Aanlevering,
    AanleveringCreatie,
    AanleveringCreatieControlefiche,
    AanleveringCreatieMedewerker,
    AanleveringCreatieOpdrachtnemer,
    AsIsAanvraag,
    AsIsAanvraagCreatie,
    LosseValidatie,
    LosseValidatieBestandResultaat,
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
    ProcessingFailedError,
    TerminalAanleveringError,
    UnexpectedFinalStateError,
    UploadFileNotFoundError,
)
from API.clients.davie.persistence import (
    AanleveringEntry,
    PersistenceBackend,
    create_persistence_backend,
)
from API.clients.davie.rest_client import DavieRestClient


logger = logging.getLogger(__name__)


# Substatus sets used during polling
_PENDING_SUBSTATUS = {None, AanleveringSubstatus.LOPEND}
_TERMINAL_SUCCESS_SUBSTATUS = {
    AanleveringSubstatus.AANGEBODEN,
    AanleveringSubstatus.GOEDGEKEURD,
}
_RECOVERABLE_SUCCESS_SUBSTATUS = {
    AanleveringSubstatus.BESCHIKBAAR,
}
_SUCCESS_SUBSTATUS = _TERMINAL_SUCCESS_SUBSTATUS | _RECOVERABLE_SUCCESS_SUBSTATUS
_FAILURE_SUBSTATUS = {
    AanleveringSubstatus.GEFAALD,
    AanleveringSubstatus.AFGEKEURD,
    AanleveringSubstatus.OPGESCHORT,
}
_RESUMABLE_STATUS = {
    AanleveringStatus.IN_OPMAAK,
    AanleveringStatus.DATA_AANGELEVERD,
    AanleveringStatus.DATA_AANGEVRAAGD,
}
_TERMINAL_STATUS = {
    AanleveringStatus.GEANNULEERD,
    AanleveringStatus.VERVALLEN,
}
_DEFAULT_PRUNE_AFTER = timedelta(days=7)

# Type alias for progress callback
ProgressCallback = Callable[[Optional[AanleveringStatus], Optional[AanleveringSubstatus], int], None]


@dataclass(slots=True)
class ResumableAanlevering:
    """Lightweight wrapper around a DAVIE aanlevering for explicit resume flows."""

    client: "DavieClient"
    aanlevering: Aanlevering

    def __getattr__(self, item):
        return getattr(self.aanlevering, item)

    def refresh(self) -> "ResumableAanlevering":
        self.aanlevering = self.client.get_aanlevering(id=self.aanlevering.id)
        self.client._track_aanlevering(self.aanlevering)
        return self

    @property
    def is_restartable(self) -> bool:
        """True when the aanlevering ended with a failure substatus and needs a re-upload."""
        return self.aanlevering.substatus in _FAILURE_SUBSTATUS

    def upload_file(self, file_path: Path):
        if self.is_restartable:
            logger.info(
                "Uploading corrected file to failed aanlevering %s",
                self.aanlevering.nummer or self.aanlevering.id,
            )
        self.client.upload_file(id=self.aanlevering.id, file_path=file_path)
        return self

    def finalize_and_wait(self, interval: int = 10, on_progress: Optional[ProgressCallback] = None) -> bool:
        return self.client.finalize_and_wait(id=self.aanlevering.id, interval=interval, on_progress=on_progress)

    def wait_and_download_as_is_result(
        self,
        interval: int = 10,
        dir_path: Optional[Path] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Optional[Path]:
        return self.client.wait_and_download_as_is_result(
            aanlevering_id=self.aanlevering.id,
            interval=interval,
            dir_path=dir_path,
            on_progress=on_progress,
        )


class ResumableEntry(TypedDict):
    id: str
    created: datetime
    updated: datetime
    nummer: Optional[str]
    status: Optional[AanleveringStatus]
    substatus: Optional[AanleveringSubstatus]
    as_is_aanvraag: Optional[ExportType]
    restartable: bool


def _format_available_resumable(entries: list[ResumableEntry]) -> str:
    """Build the human-readable list of available resumable aanleveringen for an error message."""
    return (
        ", ".join(
            f"{item.get('nummer') or item['id']} ({item['id']})" + (" [gefaald]" if item.get("restartable") else "")
            for item in entries
        )
        or "geen"
    )


def _matches_identifier(entry: ResumableEntry, identifier: str) -> bool:
    """True when the entry's id or nummer matches the given identifier."""
    return identifier in {entry["id"], entry.get("nummer")}


def _log_failure_warning(aanlevering: Aanlevering) -> None:
    """Log a warning when an aanlevering ended with a failure substatus."""
    substatus_str = aanlevering.substatus.value if aanlevering.substatus else "UNKNOWN"
    logger.warning(
        "Aanlevering %s heeft substatus %s. Verwijder het foutieve bestand via de "
        "DAVIE-interface of via delete_file(), upload daarna een gecorrigeerd bestand "
        "en roep finalize_and_wait() aan.",
        aanlevering.nummer or aanlevering.id,
        substatus_str,
    )


def _is_already_finalized(status: Optional[AanleveringStatus], substatus: Optional[AanleveringSubstatus]) -> bool:
    return status == AanleveringStatus.DATA_AANGELEVERD and substatus == AanleveringSubstatus.AANGEBODEN


def _is_valid_finalization_status(status: Optional[AanleveringStatus]) -> bool:
    return status in {
        AanleveringStatus.DATA_AANGELEVERD,
        AanleveringStatus.IN_OPMAAK,
        AanleveringStatus.DATA_AANGEVRAAGD,
    }


def _should_call_finalize(
    status: Optional[AanleveringStatus],
    substatus: Optional[AanleveringSubstatus],
) -> bool:
    return status in {
        AanleveringStatus.IN_OPMAAK,
        AanleveringStatus.DATA_AANGELEVERD,
        AanleveringStatus.DATA_AANGEVRAAGD,
    } and substatus in (_PENDING_SUBSTATUS | _FAILURE_SUBSTATUS | _RECOVERABLE_SUCCESS_SUBSTATUS)


def _can_continue_polling_on_runtime_error(
    msg: str,
    refreshed_status: Optional[AanleveringStatus],
    refreshed_substatus: Optional[AanleveringSubstatus],
) -> bool:
    return (
        ("finaliseerbaar" in msg or "niet toegelaten" in msg or "403" in msg)
        and refreshed_status in _RESUMABLE_STATUS
        and refreshed_substatus in _PENDING_SUBSTATUS
    )


def _is_terminal_entry(
    status: Optional[AanleveringStatus],
    substatus: Optional[AanleveringSubstatus],
) -> bool:
    if status in _TERMINAL_STATUS:
        return True
    if substatus in _TERMINAL_SUCCESS_SUBSTATUS or substatus in _FAILURE_SUBSTATUS:
        return True
    return False


def _raise_if_terminal_not_failed(
    identifier: str,
    aanlevering: Aanlevering,
    is_failed: bool,
) -> None:
    if _is_terminal_entry(aanlevering.status, aanlevering.substatus) and not is_failed:
        raise TerminalAanleveringError(identifier, aanlevering.status, aanlevering.substatus)


def _handle_runtime_error_on_finalize(
    id: str,
    ex: RuntimeError,
    track_aanlevering_by_id,
    persistence_get,
) -> bool:
    """Handle RuntimeError from finalize. Returns True if polling should continue."""
    track_aanlevering_by_id(id)
    refreshed = persistence_get(id)
    if refreshed:
        refreshed_status = refreshed.status
        refreshed_substatus = refreshed.substatus
        msg = str(ex).lower()
        if _can_continue_polling_on_runtime_error(msg, refreshed_status, refreshed_substatus):
            logger.info(
                "Finalize for %s returned non-fatal error (%s); continuing with polling.",
                id,
                ex,
            )
            return True
    return False


def _status_str(value: Optional[Any]) -> str:
    """Return value.value for enums, or 'UNKNOWN' for None."""
    return value.value if value else "UNKNOWN"


def _check_final_poll_result(
    entry_poll: dict[str, Any],
    id: str,
) -> None:
    """Check the final poll result and raise on failure or unexpected state."""
    substatus = entry_poll.get("substatus")
    status = entry_poll.get("status")
    nummer = entry_poll.get("nummer", id)

    if substatus in _FAILURE_SUBSTATUS:
        substatus_str = _status_str(substatus)
        logger.error(
            "Verwerking mislukt: aanlevering %s (%s) is geëindigd met substatus %s. "
            "Controleer de validatiefouten of doorstromingfouten via de API.",
            nummer,
            id,
            substatus_str,
        )
        raise ProcessingFailedError(substatus_str)

    if substatus not in _SUCCESS_SUBSTATUS:
        status_str = _status_str(status)
        substatus_str = _status_str(substatus)
        logger.error(
            "Onverwachte toestand: aanlevering %s (%s) bereikte toestand: %s / %s",
            nummer,
            id,
            status_str,
            substatus_str,
        )
        raise UnexpectedFinalStateError(status_str, substatus_str)


class DavieClient:
    """Main client for DAVIE (Data Aanlevering Vlaamse Infrastructuur Elementen) API.

    Provides high-level operations for:
    - Creating aanleveringen (employee, contractor, controlefiche)
    - Uploading files
    - Finalizing and polling for completion
    - Requesting as-is exports and downloading results
    - Resuming interrupted runs via persistent storage
    """

    def __init__(
        self,
        authenticator: Optional[AWVAppAuthenticator] = None,
        persistence_backend: Optional[PersistenceBackend] = None,
        persistence_type: str = "sqlite",
        persistence_path: Optional[Path] = None,
        prune_after_days: int = 7,
        **kwargs: Any,
    ):
        """
        Initialize DavieClient.

        Args:
            authenticator: AWVAppAuthenticator instance (preferred). Carries env,
                auth_type, cookie and settings_filename, so those need not be
                passed here.
            persistence_backend: Pre-configured PersistenceBackend instance.
            persistence_type: Type of persistence backend ("sqlite", "dict", "shelve").
            persistence_path: Path for persistence database.
            prune_after_days: Days after which to prune terminal entries.
            **kwargs: Forwarded to ``RequesterFactory`` when no authenticator is given.
        """
        # Create requester
        if authenticator is not None:
            requester = authenticator.create_requester()
        else:
            from API.auth.factory import RequesterFactory

            requester = RequesterFactory.create_requester(**kwargs)

        # Initialize REST client
        self.rest_client = DavieRestClient(requester=requester)

        # Initialize persistence
        if persistence_backend is not None:
            self.persistence = persistence_backend
        else:
            self.persistence = create_persistence_backend(
                backend_type=persistence_type,
                db_path=persistence_path,
                prune_after_days=prune_after_days,
            )

    def create_aanlevering_employee(
        self,
        creatie: AanleveringCreatieMedewerker,
    ) -> Aanlevering:
        return self._create_aanlevering(creatie)

    def create_aanlevering_controlefiche(
        self,
        referentie: str,
        ondernemingsnummer: Optional[str] = None,
        besteknummer: Optional[str] = None,
        dienstbevelnummer: Optional[str] = None,
        dossiernummer: Optional[str] = None,
    ) -> Aanlevering:
        nieuwe_aanlevering = AanleveringCreatieControlefiche(
            referentie=referentie,
            ondernemingsnummer=ondernemingsnummer,
            besteknummer=besteknummer,
            dienstbevelnummer=dienstbevelnummer,
            dossiernummer=dossiernummer,
        )
        return self._create_aanlevering(nieuwe_aanlevering)

    def create_aanlevering(
        self,
        creatie: AanleveringCreatieOpdrachtnemer,
    ) -> Aanlevering:
        return self._create_aanlevering(creatie)

    def _create_aanlevering(self, nieuwe_aanlevering: AanleveringCreatie) -> Aanlevering:
        aanlevering = self.rest_client.create_aanlevering(nieuwe_aanlevering)
        self._track_aanlevering(aanlevering)
        return aanlevering

    def create_aanvraag_as_is(
        self,
        aanlevering_id: str,
        creatie: AsIsAanvraagCreatie,
    ) -> AsIsAanvraag:
        as_is_aanvraag = self.rest_client.create_aanvraag_as_is(aanlevering_id, creatie)
        self._track_as_is_aanvraag(aanlevering_id, creatie.exportType)
        return as_is_aanvraag

    def track_aanlevering_by_id(self, id: str):
        aanlevering = self.get_aanlevering(id=id)
        self._track_aanlevering(aanlevering)

    def get_aanlevering(self, id: str) -> Aanlevering:
        return self.rest_client.get_aanlevering(id=id)

    def _save_to_persistence(
        self,
        id: str,
        status: Optional[AanleveringStatus] = None,
        nummer: Optional[str] = None,
        substatus: Optional[AanleveringSubstatus] = None,
        as_is_aanvraag: Optional[ExportType] = None,
    ) -> None:
        entry = self._get_or_create_entry(id)
        entry.updated = datetime.now()
        self._apply_optional_fields(
            entry, nummer=nummer, status=status, substatus=substatus, as_is_aanvraag=as_is_aanvraag
        )
        self.persistence.save(entry)
        self.persistence.prune(self.persistence.prune_after_days)

    def _get_or_create_entry(self, id: str) -> AanleveringEntry:
        entry = self.persistence.get(id)
        if entry is None:
            entry = AanleveringEntry(id=id, created=datetime.now(), updated=datetime.now())
        return entry

    def _apply_optional_fields(self, entry: AanleveringEntry, **fields) -> None:
        for field, value in fields.items():
            if value is not None:
                setattr(entry, field, value)

    def list_resumable_aanleveringen(self) -> list[ResumableEntry]:
        """Return resumable entries from persistence, newest first.

        An entry is resumable when it is in an active DAVIE status and has no terminal substatus yet.
        Entries with a failure substatus (GEFAALD, AFGEKEURD, OPGESCHORT) are included as
        'restartable': the user can delete the faulty file(s) and re-upload.
        """
        entries = self.persistence.list_resumable(_RESUMABLE_STATUS)
        resumable: list[ResumableEntry] = []

        for entry in entries:
            is_failed = entry.substatus in _FAILURE_SUBSTATUS
            if not is_failed and _is_terminal_entry(entry.status, entry.substatus):
                continue

            resumable.append(
                {
                    "id": entry.id,
                    "created": entry.created,
                    "updated": entry.updated,
                    "nummer": entry.nummer,
                    "status": entry.status,
                    "substatus": entry.substatus,
                    "as_is_aanvraag": entry.as_is_aanvraag,
                    "restartable": is_failed,
                }
            )

        return resumable

    def get_resumable_aanlevering(self, identifier: str) -> ResumableAanlevering:
        """Return a specific resumable aanlevering by UUID or DA-nummer.

        The returned object is a small wrapper around the API model; it keeps the
        domain model intact while offering convenience methods for explicit resume.

        Aanleveringen with a failure substatus (GEFAALD, AFGEKEURD, OPGESCHORT) are also
        returned so the user can delete faulty bestanden and re-upload a corrected file.
        """
        for entry in self.list_resumable_aanleveringen():
            if not _matches_identifier(entry, identifier):
                continue

            aanlevering = self.get_aanlevering(id=entry["id"])
            self._track_aanlevering(aanlevering)

            is_failed = aanlevering.substatus in _FAILURE_SUBSTATUS
            _raise_if_terminal_not_failed(identifier, aanlevering, is_failed)

            if is_failed:
                _log_failure_warning(aanlevering)

            return ResumableAanlevering(client=self, aanlevering=aanlevering)

        available = _format_available_resumable(self.list_resumable_aanleveringen())
        raise NoResumableAanleveringError(identifier, available)

    def resume_latest_aanlevering(
        self,
        interval: int = 10,
        dir_path: Optional[Path] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> bool:
        """Resume the most recently tracked active aanlevering.

        - DATA_AANGEVRAAGD: continues waiting and downloads as-is result
        - IN_OPMAAK / DATA_AANGELEVERD: continues finalize polling
        """
        resumable = self.list_resumable_aanleveringen()
        if len(resumable) == 0:
            raise NoResumableAanleveringError()

        entry = resumable[0]
        aanlevering_id = entry["id"]
        # Refresh from API first: persistence is a checkpoint and may be stale after an interrupted run.
        self.track_aanlevering_by_id(id=aanlevering_id)
        refreshed_entry = self.persistence.get(aanlevering_id)
        if refreshed_entry:
            entry = ResumableEntry(
                id=refreshed_entry.id,
                created=refreshed_entry.created,
                updated=refreshed_entry.updated,
                nummer=refreshed_entry.nummer,
                status=refreshed_entry.status,
                substatus=refreshed_entry.substatus,
                as_is_aanvraag=refreshed_entry.as_is_aanvraag,
                restartable=False,
            )
        status = entry["status"]
        substatus = entry["substatus"]

        if _is_terminal_entry(status=status, substatus=substatus):
            raise TerminalAanleveringError(aanlevering_id, status, substatus, successful=False)

        if status == AanleveringStatus.DATA_AANGEVRAAGD:
            result = self.wait_and_download_as_is_result(
                aanlevering_id=aanlevering_id,
                interval=interval,
                dir_path=dir_path,
                on_progress=on_progress,
            )
            return result is not None

        return self.finalize_and_wait(id=aanlevering_id, interval=interval, on_progress=on_progress)

    def _track_aanlevering(self, aanlevering: Aanlevering):
        self._save_to_persistence(
            id=aanlevering.id,
            nummer=aanlevering.nummer,
            status=aanlevering.status,
            substatus=aanlevering.substatus,
        )

    def _track_as_is_aanvraag(self, aanlevering_id: str, as_is_aanvraag: ExportType):
        self._save_to_persistence(id=aanlevering_id, as_is_aanvraag=as_is_aanvraag)

    def _build_entry_dict(self, aanlevering_id: str, entry: Optional[AanleveringEntry]) -> dict[str, Any]:
        """Build the polling entry dict from a persistence entry (or an empty initial one)."""
        if entry is None:
            return {
                "id": aanlevering_id,
                "created": datetime.now(),
                "updated": datetime.now(),
                "nummer": aanlevering_id,
                "status": None,
                "substatus": None,
                "as_is_aanvraag": None,
            }
        return {
            "id": aanlevering_id,
            "created": entry.created,
            "updated": entry.updated,
            "nummer": entry.nummer or aanlevering_id,
            "status": entry.status,
            "substatus": entry.substatus,
            "as_is_aanvraag": entry.as_is_aanvraag,
        }

    def _refresh_entry_dict(self, entry_dict: dict[str, Any], aanlevering_id: str) -> str:
        """Refresh entry dict from persistence and return the current nummer."""
        self.track_aanlevering_by_id(aanlevering_id)
        refreshed = self.persistence.get(aanlevering_id)
        nummer = entry_dict.get("nummer", aanlevering_id)
        if refreshed:
            entry_dict["status"] = refreshed.status
            entry_dict["substatus"] = refreshed.substatus
            entry_dict["nummer"] = refreshed.nummer or nummer
            entry_dict["updated"] = refreshed.updated
        return entry_dict.get("nummer", aanlevering_id)

    def _report_progress(
        self,
        entry_dict: dict[str, Any],
        elapsed: int,
        on_progress: Optional[ProgressCallback],
    ) -> None:
        """Invoke the progress callback with current status/substatus/elapsed if configured."""
        if not on_progress:
            return
        status = entry_dict.get("status")
        substatus = entry_dict.get("substatus")
        on_progress(
            status if isinstance(status, AanleveringStatus) else None,
            substatus if isinstance(substatus, AanleveringSubstatus) else None,
            elapsed,
        )

    def _poll_until_done(
        self,
        aanlevering_id: str,
        interval: int = 10,
        on_progress: Optional[ProgressCallback] = None,
    ) -> dict[str, Any]:
        """Poll the API every `interval` seconds until a non-pending substatus is reached.

        Returns the final persistence entry.
        """
        start = time.monotonic()
        last_poll = start - interval  # trigger immediate first poll

        entry = self.persistence.get(aanlevering_id)
        entry_dict = self._build_entry_dict(aanlevering_id, entry)
        nummer = entry_dict.get("nummer", aanlevering_id)

        logger.info("Polling aanlevering %s (%s)", nummer, aanlevering_id)

        while True:
            now = time.monotonic()
            elapsed = int(now - start)

            if now - last_poll >= interval:
                nummer = self._refresh_entry_dict(entry_dict, aanlevering_id)
                last_poll = now

            self._report_progress(entry_dict, elapsed, on_progress)

            substatus = entry_dict.get("substatus")
            if substatus not in _PENDING_SUBSTATUS:
                break

            time.sleep(interval)

        return entry_dict

    def upload_file(self, id: str, file_path: Path):
        if not file_path.is_file():
            raise UploadFileNotFoundError(file_path)
        self.rest_client.upload_file(id=id, file_path=file_path)

    def wait_and_download_as_is_result(
        self,
        aanlevering_id: str,
        interval: int = 10,
        dir_path: Optional[Path] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Optional[Path]:
        dir_path = self._ensure_dir_path(dir_path)

        try:
            entry = self._poll_until_done(
                aanlevering_id=aanlevering_id,
                interval=interval,
                on_progress=on_progress,
            )

            if not self._is_as_is_available(entry):
                return None

            fmt = entry.get("as_is_aanvraag", ExportType.JSON)
            file_name = f"{entry['nummer']}.{fmt.value}"
            self.rest_client.download_as_is_result(
                aanlevering_id=aanlevering_id,
                dir_path=dir_path,
                file_name=file_name,
            )
            logger.info("As-is resultaat opgeslagen als %s", file_name)
            return dir_path / file_name

        except Exception:
            logger.exception("Unexpected error while waiting for/downloading as-is result")
            return None

    def _ensure_dir_path(self, dir_path: Optional[Path]) -> Path:
        if dir_path is None:
            return Path.cwd()
        return dir_path

    def _is_as_is_available(self, entry: dict[str, Any]) -> bool:
        substatus = entry.get("substatus")
        status = entry.get("status")
        if substatus != AanleveringSubstatus.BESCHIKBAAR:
            status_str = status.value if status else "UNKNOWN"
            substatus_str = substatus.value if substatus else "UNKNOWN"
            logger.error(
                "As-is download niet mogelijk: eindigde met status %s / %s. Verwacht: BESCHIKBAAR",
                status_str,
                substatus_str,
            )
            return False
        return True

    def finalize_and_wait(
        self,
        id: str,
        interval: int = 10,
        on_progress: Optional[ProgressCallback] = None,
    ) -> bool:
        # Ensure we have fresh data before deciding whether to finalize.
        self.track_aanlevering_by_id(id)
        entry = self.persistence.get(id)
        if not entry:
            raise PersistenceEntryNotFoundError(id)
        status = entry.status
        substatus = entry.substatus

        # Already past finalization – nothing left to do.
        if _is_already_finalized(status, substatus):
            logger.info("Aanlevering %s is reeds aangeboden.", id)
            return True

        if not _is_valid_finalization_status(status):
            status_str = status.value if status else "UNKNOWN"
            logger.error(
                "Finaliseren niet mogelijk: aanlevering %s heeft status %s in plaats van "
                "IN_OPMAAK / DATA_AANGELEVERD / DATA_AANGEVRAAGD.",
                id,
                status_str,
            )
            raise InvalidFinalizationStatusError(status_str)

        # Explicitly trigger (re)finalization for resumable jobs.
        if _should_call_finalize(status, substatus):
            try:
                self.rest_client.finalize(id=id)
            except RuntimeError as ex:
                if not _handle_runtime_error_on_finalize(
                    id,
                    ex,
                    self.track_aanlevering_by_id,
                    self.persistence.get,
                ):
                    raise

        entry_poll: dict[str, Any] = self._poll_until_done(
            aanlevering_id=id,
            interval=interval,
            on_progress=on_progress,
        )

        _check_final_poll_result(entry_poll, id)

        substatus = entry_poll.get("substatus")
        status = entry_poll.get("status")
        nummer = entry_poll.get("nummer", id)

        logger.info(
            "Aanlevering %s afgerond – status: %s  substatus: %s",
            nummer,
            status,
            substatus,
        )
        return True

    def delete_file(self, aanlevering_id: str, bestand_id: str) -> None:
        self.rest_client.delete_file(aanlevering_id=aanlevering_id, bestand_id=bestand_id)

    def download_as_is_errors(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_as_is_errors(aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path)

    def download_doorstromingfouten(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_doorstromingfouten(
            aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path
        )

    def download_doorstroming_id_mapping(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_doorstroming_id_mapping(
            aanlevering_id=aanlevering_id,
            file_name=file_name,
            dir_path=dir_path,
        )

    def download_doorstroming_statistieken(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_doorstroming_statistieken(
            aanlevering_id=aanlevering_id,
            file_name=file_name,
            dir_path=dir_path,
        )

    def download_genegeerde_data(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_genegeerde_data(aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path)

    def download_validatiefouten(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_validatiefouten(aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path)

    def download_verificatierapport(self, aanlevering_id: str, file_name: str, dir_path: Path) -> None:
        self.rest_client.download_verificatierapport(
            aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path
        )

    def get_losse_validatie(self, id: str) -> LosseValidatie:
        return self.rest_client.get_losse_validatie(id=id)

    def list_losse_validatie_bestanden(
        self, id: str, from_: int = 0, size: int = 100
    ) -> list[LosseValidatieBestandResultaat]:
        return self.rest_client.list_losse_validatie_bestanden(id=id, from_=from_, size=size)

    def close(self) -> None:
        """Close persistence backend connections."""
        self.persistence.close()
