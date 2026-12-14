import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional
from collections.abc import Callable

from API.auth.authenticator import AWVAppAuthenticator
from API.auth.enums import AuthType, Environment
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
    LevelOfGeometry,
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


class _DavieClientConfig:
    """Configuration holder for DavieClient to reduce __init__ arguments."""

    def __init__(
        self,
        authenticator: Optional[AWVAppAuthenticator] = None,
        auth_type: Optional[AuthType] = None,
        env: Optional[Environment] = None,
        settings_filename: Optional[str] = None,
        cookie: Optional[str] = None,
        persistence_backend: Optional[PersistenceBackend] = None,
        persistence_type: str = "sqlite",
        persistence_path: Optional[Path] = None,
        prune_after_days: int = 7,
        api_prefix: str = "",
    ):
        self.authenticator = authenticator
        self.auth_type = auth_type
        self.env = env
        self.settings_filename = settings_filename
        self.cookie = cookie
        self.persistence_backend = persistence_backend
        self.persistence_type = persistence_type
        self.persistence_path = persistence_path
        self.prune_after_days = prune_after_days
        self.api_prefix = api_prefix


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
        auth_type: Optional[AuthType] = None,
        env: Optional[Environment] = None,
        settings_filename: Optional[str] = None,
        cookie: Optional[str] = None,
        persistence_backend: Optional[PersistenceBackend] = None,
        persistence_type: str = "sqlite",
        persistence_path: Optional[Path] = None,
        prune_after_days: int = 7,
        api_prefix: str = "",
        **kwargs,
    ):
        """
        Initialize DavieClient.

        Args:
            authenticator: AWVAppAuthenticator instance (preferred)
            auth_type: AuthType (JWT, CERT, COOKIE) - used if no authenticator
            env: Environment (PRD, DEV, TEI, AIM) - used if no authenticator
            settings_filename: Settings file name (default: settings_AWV_applications.json)
            cookie: Cookie value for COOKIE auth
            persistence_backend: Pre-configured PersistenceBackend instance
            persistence_type: Type of persistence backend ("sqlite", "dict", "shelve")
            persistence_path: Path for persistence database
            prune_after_days: Days after which to prune terminal entries
            api_prefix: Optional API prefix (e.g., "davie-aanlevering/api/")
        """
        config = _DavieClientConfig(
            authenticator=authenticator,
            auth_type=auth_type,
            env=env,
            settings_filename=settings_filename,
            cookie=cookie,
            persistence_backend=persistence_backend,
            persistence_type=persistence_type,
            persistence_path=persistence_path,
            prune_after_days=prune_after_days,
            api_prefix=api_prefix,
        )
        self._init_from_config(config, **kwargs)

    def _init_from_config(self, config: _DavieClientConfig, **kwargs):
        # Create requester
        if config.authenticator is not None:
            requester = config.authenticator.create_requester()
        else:
            from API.auth.factory import RequesterFactory
            requester = RequesterFactory.create_requester(
                auth_type=config.auth_type,
                env=config.env,
                settings_filename=config.settings_filename,
                cookie=config.cookie,
                **kwargs,
            )

        # Initialize REST client
        self.rest_client = DavieRestClient(requester=requester, api_prefix=config.api_prefix)

        # Initialize persistence
        if config.persistence_backend is not None:
            self.persistence = config.persistence_backend
        else:
            self.persistence = create_persistence_backend(
                backend_type=config.persistence_type,
                db_path=config.persistence_path,
                prune_after_days=config.prune_after_days,
            )

    def _is_terminal_entry(
        self,
        status: Optional[AanleveringStatus],
        substatus: Optional[AanleveringSubstatus],
    ) -> bool:
        if status in _TERMINAL_STATUS:
            return True
        if substatus in _TERMINAL_SUCCESS_SUBSTATUS or substatus in _FAILURE_SUBSTATUS:
            return True
        return False

    def create_aanlevering_employee(
        self,
        verificator_id: str,
        niveau: str,
        referentie: str,
        besteknummer: Optional[str] = None,
        bestekomschrijving: Optional[str] = None,
        dienstbevelnummer: Optional[str] = None,
        dienstbevelomschrijving: Optional[str] = None,
        dossiernummer: Optional[str] = None,
        nota: Optional[str] = None,
    ) -> Aanlevering:
        nieuwe_aanlevering = AanleveringCreatieMedewerker(
            verificatorId=verificator_id,
            niveau=niveau,
            referentie=referentie,
            besteknummer=besteknummer,
            bestekomschrijving=bestekomschrijving,
            dienstbevelnummer=dienstbevelnummer,
            dienstbevelomschrijving=dienstbevelomschrijving,
            dossiernummer=dossiernummer,
            nota=nota,
        )
        return self._create_aanlevering(nieuwe_aanlevering)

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
        ondernemingsnummer: str,
        besteknummer: str,
        dossiernummer: str,
        referentie: str,
        dienstbevelnummer: Optional[str] = None,
        nota: Optional[str] = None,
    ) -> Aanlevering:
        nieuwe_aanlevering = AanleveringCreatieOpdrachtnemer(
            ondernemingsnummer=ondernemingsnummer,
            besteknummer=besteknummer,
            dossiernummer=dossiernummer,
            referentie=referentie,
            dienstbevelnummer=dienstbevelnummer,
            nota=nota,
        )
        return self._create_aanlevering(nieuwe_aanlevering)

    def _create_aanlevering(self, nieuwe_aanlevering: AanleveringCreatie) -> Aanlevering:
        aanlevering = self.rest_client.create_aanlevering(nieuwe_aanlevering)
        self._track_aanlevering(aanlevering)
        return aanlevering

    def create_aanvraag_as_is(
        self,
        aanlevering_id: str,
        asset_types: list[str],
        l_o_g: LevelOfGeometry = LevelOfGeometry.ALLES,
        email: Optional[str] = None,
        geometrie: Optional[str] = None,
        export_type: ExportType = ExportType.JSON,
    ) -> AsIsAanvraag:
        as_is_aanvraag_create = AsIsAanvraagCreatie(
            assetTypes=asset_types,
            levelOfGeometry=l_o_g,
            emailAdres=email,
            geometrie=geometrie,
            exportType=export_type,
        )
        as_is_aanvraag = self.rest_client.create_aanvraag_as_is(aanlevering_id, as_is_aanvraag_create)
        self._track_as_is_aanvraag(aanlevering_id, export_type)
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
        entry = self.persistence.get(id)
        now = datetime.now()
        if entry is None:
            entry = AanleveringEntry(id=id, created=now, updated=now)
        entry.updated = now
        if nummer is not None:
            entry.nummer = nummer
        if status is not None:
            entry.status = status
        if substatus is not None:
            entry.substatus = substatus
        if as_is_aanvraag is not None:
            entry.as_is_aanvraag = as_is_aanvraag
        self.persistence.save(entry)
        self.persistence.prune(self.persistence.prune_after_days if hasattr(self.persistence, "prune_after_days") else 7)

    def list_resumable_aanleveringen(self) -> list[dict[str, Any]]:
        """Return resumable entries from persistence, newest first.

        An entry is resumable when it is in an active DAVIE status and has no terminal substatus yet.
        Entries with a failure substatus (GEFAALD, AFGEKEURD, OPGESCHORT) are included as
        'restartable': the user can delete the faulty file(s) and re-upload.
        """
        entries = self.persistence.list_resumable(_RESUMABLE_STATUS)
        resumable: list[dict[str, Any]] = []

        for entry in entries:
            is_failed = entry.substatus in _FAILURE_SUBSTATUS
            if not is_failed and self._is_terminal_entry(entry.status, entry.substatus):
                continue

            resumable.append({
                "id": entry.id,
                "created": entry.created,
                "updated": entry.updated,
                "nummer": entry.nummer,
                "status": entry.status,
                "substatus": entry.substatus,
                "as_is_aanvraag": entry.as_is_aanvraag,
                "restartable": is_failed,
            })

        return resumable

    def get_resumable_aanlevering(self, identifier: str) -> ResumableAanlevering:
        """Return a specific resumable aanlevering by UUID or DA-nummer.

        The returned object is a small wrapper around the API model; it keeps the
        domain model intact while offering convenience methods for explicit resume.

        Aanleveringen with a failure substatus (GEFAALD, AFGEKEURD, OPGESCHORT) are also
        returned so the user can delete faulty bestanden and re-upload a corrected file.
        """
        for entry in self.list_resumable_aanleveringen():
            if identifier not in {entry["id"], entry.get("nummer")}:
                continue

            aanlevering = self.get_aanlevering(id=entry["id"])
            self._track_aanlevering(aanlevering)

            is_failed = aanlevering.substatus in _FAILURE_SUBSTATUS
            if self._is_terminal_entry(aanlevering.status, aanlevering.substatus) and not is_failed:
                raise RuntimeError(
                    "Aanlevering %s is succesvol afgerond (%s / %s) en kan niet worden hervat.",
                    identifier,
                    aanlevering.status,
                    aanlevering.substatus,
                )

            if is_failed:
                substatus_str = aanlevering.substatus.value if aanlevering.substatus else "UNKNOWN"
                logger.warning(
                    "Aanlevering %s heeft substatus %s. Verwijder het foutieve bestand via de "
                    "DAVIE-interface of via delete_file(), upload daarna een gecorrigeerd bestand "
                    "en roep finalize_and_wait() aan.",
                    aanlevering.nummer or aanlevering.id,
                    substatus_str,
                )

            return ResumableAanlevering(client=self, aanlevering=aanlevering)

        available = ", ".join(
            f"{item.get('nummer') or item['id']} ({item['id']})"
            + (" [gefaald]" if item.get("restartable") else "")
            for item in self.list_resumable_aanleveringen()
        ) or "geen"
        raise ValueError("Geen resumable aanlevering gevonden voor %r. Beschikbaar: %s.", identifier, available)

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
            raise RuntimeError("Geen resumable aanlevering gevonden in persistence.")

        entry = resumable[0]
        aanlevering_id = entry["id"]
        # Refresh from API first: persistence is a checkpoint and may be stale after an interrupted run.
        self.track_aanlevering_by_id(id=aanlevering_id)
        refreshed_entry = self.persistence.get(aanlevering_id)
        if refreshed_entry:
            entry = {
                "id": refreshed_entry.id,
                "created": refreshed_entry.created,
                "updated": refreshed_entry.updated,
                "nummer": refreshed_entry.nummer,
                "status": refreshed_entry.status,
                "substatus": refreshed_entry.substatus,
                "as_is_aanvraag": refreshed_entry.as_is_aanvraag,
            }
        status = entry.get("status")
        substatus = entry.get("substatus")

        if self._is_terminal_entry(status=status, substatus=substatus):
            raise RuntimeError(
                "Aanlevering %s is al klaar met status %s / %s. Niets te hervatten.",
                aanlevering_id,
                status,
                substatus,
            )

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
        if entry is None:
            entry_dict: dict[str, Any] = {
                "id": aanlevering_id,
                "created": datetime.now(),
                "updated": datetime.now(),
                "nummer": aanlevering_id,
                "status": None,
                "substatus": None,
                "as_is_aanvraag": None,
            }
        else:
            entry_dict = {
                "id": aanlevering_id,
                "created": entry.created,
                "updated": entry.updated,
                "nummer": entry.nummer or aanlevering_id,
                "status": entry.status,
                "substatus": entry.substatus,
                "as_is_aanvraag": entry.as_is_aanvraag,
            }
        nummer = entry_dict.get("nummer", aanlevering_id)

        logger.info("Polling aanlevering %s (%s)", nummer, aanlevering_id)

        while True:
            now = time.monotonic()
            elapsed = int(now - start)

            if now - last_poll >= interval:
                self.track_aanlevering_by_id(aanlevering_id)
                refreshed = self.persistence.get(aanlevering_id)
                if refreshed:
                    entry_dict["status"] = refreshed.status
                    entry_dict["substatus"] = refreshed.substatus
                    entry_dict["nummer"] = refreshed.nummer or nummer
                    entry_dict["updated"] = refreshed.updated
                last_poll = now

            status = entry_dict.get("status")
            substatus = entry_dict.get("substatus")

            if on_progress:
                on_progress(
                    status if isinstance(status, AanleveringStatus) else None,
                    substatus if isinstance(substatus, AanleveringSubstatus) else None,
                    elapsed,
                )

            if substatus not in _PENDING_SUBSTATUS:
                break

            time.sleep(interval)

        return entry_dict

    def upload_file(self, id: str, file_path: Path):
        if not file_path.is_file():
            raise FileNotFoundError("File does not exist: %s", file_path)
        self.rest_client.upload_file(id=id, file_path=file_path)

    def wait_and_download_as_is_result(
        self,
        aanlevering_id: str,
        interval: int = 10,
        dir_path: Optional[Path] = None,
        on_progress: Optional[ProgressCallback] = None,
    ) -> Optional[Path]:
        if dir_path is None:
            dir_path = Path.cwd()

        try:
            entry = self._poll_until_done(
                aanlevering_id=aanlevering_id,
                interval=interval,
                on_progress=on_progress,
            )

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
            raise ValueError("No persistence entry for aanlevering %s", id)
        status = entry.status
        substatus = entry.substatus

        # Already past finalization – nothing left to do.
        if status == AanleveringStatus.DATA_AANGELEVERD and substatus == AanleveringSubstatus.AANGEBODEN:
            logger.info("Aanlevering %s is reeds aangeboden.", id)
            return True

        if status not in {AanleveringStatus.DATA_AANGELEVERD, AanleveringStatus.IN_OPMAAK, AanleveringStatus.DATA_AANGEVRAAGD}:
            status_str = status.value if status else "UNKNOWN"
            logger.error(
                "Finaliseren niet mogelijk: aanlevering %s heeft status %s in plaats van "
                "IN_OPMAAK / DATA_AANGELEVERD / DATA_AANGEVRAAGD.",
                id,
                status_str,
            )
            raise RuntimeError("Invalid status for finalization: %s", status_str)

        # Explicitly trigger (re)finalization for resumable jobs.
        should_call_finalize = (
            status in {AanleveringStatus.IN_OPMAAK, AanleveringStatus.DATA_AANGELEVERD, AanleveringStatus.DATA_AANGEVRAAGD}
            and substatus in (_PENDING_SUBSTATUS | _FAILURE_SUBSTATUS | _RECOVERABLE_SUCCESS_SUBSTATUS)
        )

        if should_call_finalize:
            try:
                self.rest_client.finalize(id=id)
            except RuntimeError as ex:
                # Resume scenario: finalize may already be in progress server-side.
                self.track_aanlevering_by_id(id)
                refreshed = self.persistence.get(id)
                if refreshed:
                    refreshed_status = refreshed.status
                    refreshed_substatus = refreshed.substatus
                    msg = str(ex).lower()
                    can_continue_polling = (
                        ("finaliseerbaar" in msg or "niet toegelaten" in msg or "403" in msg)
                        and refreshed_status in _RESUMABLE_STATUS
                        and refreshed_substatus in _PENDING_SUBSTATUS
                    )
                    if can_continue_polling:
                        logger.info(
                            "Finalize for %s returned non-fatal error (%s); continuing with polling.",
                            id,
                            ex,
                        )
                    else:
                        raise

        entry_poll: dict[str, Any] = self._poll_until_done(
            aanlevering_id=id,
            interval=interval,
            on_progress=on_progress,
        )

        substatus = entry_poll.get("substatus")
        status = entry_poll.get("status")
        nummer = entry_poll.get("nummer", id)

        if substatus in _FAILURE_SUBSTATUS:
            substatus_str = substatus.value if substatus else "UNKNOWN"
            logger.error(
                "Verwerking mislukt: aanlevering %s (%s) is geëindigd met substatus %s. "
                "Controleer de validatiefouten of doorstromingfouten via de API.",
                nummer,
                id,
                substatus_str,
            )
            raise RuntimeError("Processing failed with substatus: %s", substatus_str)

        if substatus not in _SUCCESS_SUBSTATUS:
            status_str = status.value if status else "UNKNOWN"
            substatus_str = substatus.value if substatus else "UNKNOWN"
            logger.error(
                "Onverwachte toestand: aanlevering %s (%s) bereikte toestand: %s / %s",
                nummer,
                id,
                status_str,
                substatus_str,
            )
            raise RuntimeError("Unexpected final state: %s / %s", status_str, substatus_str)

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
        self.rest_client.download_doorstromingfouten(aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path)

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
        self.rest_client.download_verificatierapport(aanlevering_id=aanlevering_id, file_name=file_name, dir_path=dir_path)

    def get_losse_validatie(self, id: str) -> LosseValidatie:
        return self.rest_client.get_losse_validatie(id=id)

    def list_losse_validatie_bestanden(self, id: str, from_: int = 0, size: int = 100) -> list[LosseValidatieBestandResultaat]:
        return self.rest_client.list_losse_validatie_bestanden(id=id, from_=from_, size=size)

    def close(self) -> None:
        """Close persistence backend connections."""
        self.persistence.close()