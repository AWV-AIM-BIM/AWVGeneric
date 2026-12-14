"""Typed exceptions for the DAVIE client.

Each exception builds its message from structured parameters in ``__init__``
(keeping messages out of ``raise`` sites, cf. ruff TRY003) and subclasses the
builtin it replaces (``RuntimeError``/``ValueError``/``FileNotFoundError``) so
existing ``except`` clauses keep working. Parameters are also stored as
attributes for programmatic inspection instead of message parsing.
"""

from pathlib import Path
from typing import Any, Optional


class DavieError(RuntimeError):
    """Base class for DAVIE client errors."""


class TerminalAanleveringError(DavieError):
    """Raised when resuming an already finished aanlevering."""

    def __init__(self, identifier: Any, status: Any, substatus: Any, *, successful: bool = True):
        self.identifier = identifier
        self.status = status
        self.substatus = substatus
        if successful:
            message = (
                f"Aanlevering {identifier} is succesvol afgerond ({status} / {substatus}) en kan niet worden hervat."
            )
        else:
            message = f"Aanlevering {identifier} is al klaar met status {status} / {substatus}. Niets te hervatten."
        super().__init__(message)


class NoResumableAanleveringError(DavieError, ValueError):
    """Raised when no resumable aanlevering can be found.

    Subclasses both builtins because ``get_resumable_aanlevering`` historically
    raised ``ValueError`` while ``resume_latest_aanlevering`` raised
    ``RuntimeError`` for the same condition.
    """

    def __init__(self, identifier: Optional[Any] = None, available: Optional[str] = None):
        self.identifier = identifier
        self.available = available
        if identifier is None:
            super().__init__("Geen resumable aanlevering gevonden in persistence.")
        else:
            super().__init__(f"Geen resumable aanlevering gevonden voor {identifier!r}. Beschikbaar: {available}.")


class InvalidFinalizationStatusError(DavieError):
    """Raised when finalize is called in a status that does not allow it."""

    def __init__(self, status: Any):
        self.status = status
        super().__init__(f"Invalid status for finalization: {status}")


class ProcessingFailedError(DavieError):
    """Raised when polling ends in a failure substatus."""

    def __init__(self, substatus: Any):
        self.substatus = substatus
        super().__init__(f"Processing failed with substatus: {substatus}")


class UnexpectedFinalStateError(DavieError):
    """Raised when polling ends in neither a success nor a failure substatus."""

    def __init__(self, status: Any, substatus: Any):
        self.status = status
        self.substatus = substatus
        super().__init__(f"Unexpected final state: {status} / {substatus}")


class DavieApiError(DavieError):
    """Raised when a DAVIE API call returns an unexpected response."""

    def __init__(self, failure_message: str, content: str):
        self.failure_message = failure_message
        self.content = content
        super().__init__(f"{failure_message}\n{content}")


class PersistenceEntryNotFoundError(DavieError, ValueError):
    """Raised when no persistence entry exists for an aanlevering."""

    def __init__(self, aanlevering_id: str):
        self.aanlevering_id = aanlevering_id
        super().__init__(f"No persistence entry for aanlevering {aanlevering_id}")


class UnknownPersistenceBackendError(DavieError, ValueError):
    """Raised for an unknown persistence backend type."""

    def __init__(self, backend_type: str):
        self.backend_type = backend_type
        super().__init__(f"Unknown persistence backend: {backend_type}")


class UploadFileNotFoundError(FileNotFoundError):
    """Raised when uploading a file that does not exist."""

    def __init__(self, file_path: Path):
        self.file_path = file_path
        super().__init__(f"File does not exist: {file_path}")


class UnexpectedPayloadError(DavieError, ValueError):
    """Raised when an API payload is neither an object nor a list."""

    def __init__(self, endpoint: str):
        self.endpoint = endpoint
        super().__init__(f"Unexpected payload for {endpoint}: expected a list or an object with a data list.")


class AanleveringNotFoundError(DavieError, ValueError):
    """Raised when an aanlevering cannot be found at the DAVIE API."""

    def __init__(self, aanlevering_id: str):
        self.aanlevering_id = aanlevering_id
        super().__init__(f"Could not find aanlevering {aanlevering_id}.")


class LosseValidatieNotFoundError(DavieError, ValueError):
    """Raised when a losse validatie cannot be found at the DAVIE API."""

    def __init__(self, losse_validatie_id: str):
        self.losse_validatie_id = losse_validatie_id
        super().__init__(f"Could not find lossevalidatie {losse_validatie_id}.")


class AsIsAanvraagCreateError(DavieError, ValueError):
    """Raised when creating an as-is aanvraag fails."""

    def __init__(self, aanlevering_id: str):
        self.aanlevering_id = aanlevering_id
        super().__init__(f"Could not create as_is_aanvraag in aanlevering {aanlevering_id}.")


class BestandNotFoundError(DavieError, ValueError):
    """Raised when an aanlevering or one of its bestanden cannot be found."""

    def __init__(self, aanlevering_id: str, bestand_id: str):
        self.aanlevering_id = aanlevering_id
        self.bestand_id = bestand_id
        super().__init__(f"Could not find aanlevering {aanlevering_id} or bestand {bestand_id}.")
