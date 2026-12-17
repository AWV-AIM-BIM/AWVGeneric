import logging
import sqlite3
import threading
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Any

from API.clients.davie.enums import AanleveringStatus, AanleveringSubstatus
from API.clients.davie.exceptions import UnknownPersistenceBackendError


logger = logging.getLogger(__name__)


@dataclass
class AanleveringEntry:
    id: str
    created: datetime
    updated: datetime
    nummer: Optional[str] = None
    status: Optional[AanleveringStatus] = None
    substatus: Optional[AanleveringSubstatus] = None
    as_is_aanvraag: Optional = None


class PersistenceBackend(ABC):
    """Abstract base class for persistence backends."""

    @abstractmethod
    def save(self, entry: AanleveringEntry) -> None:
        """Save or update an aanlevering entry."""
        pass

    @abstractmethod
    def get(self, aanlevering_id: str) -> Optional[AanleveringEntry]:
        """Get an aanlevering entry by ID."""
        pass

    @abstractmethod
    def list_resumable(self, resumable_statuses: set[AanleveringStatus]) -> list[AanleveringEntry]:
        """List all resumable aanleveringen, newest first."""
        pass

    @abstractmethod
    def prune(self, max_age_days: int = 7) -> int:
        """Remove terminal entries older than max_age_days. Returns count removed."""
        pass

    @abstractmethod
    def close(self) -> None:
        """Close any open connections."""
        pass


class SQLiteBackend(PersistenceBackend):
    """SQLite persistence backend with WAL mode for thread safety."""

    def __init__(self, db_path: Path, prune_after_days: int = 7):
        self.db_path = db_path
        self.prune_after_days = prune_after_days
        self._local = threading.local()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        if not hasattr(self._local, "conn") or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                isolation_level=None,
            )
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=5000")
            self._init_schema(self._local.conn)
        return self._local.conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.execute("PRAGMA journal_mode=WAL")
        self._init_schema(conn)
        conn.close()

    def _init_schema(self, conn: sqlite3.Connection) -> None:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS aanleveringen (
                id TEXT PRIMARY KEY,
                created TEXT NOT NULL,
                updated TEXT NOT NULL,
                nummer TEXT,
                status TEXT,
                substatus TEXT,
                as_is_aanvraag TEXT
            )
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_aanleveringen_updated
            ON aanleveringen(updated DESC)
        """)
        conn.commit()

    def _row_to_entry(self, row: tuple[Any, ...]) -> AanleveringEntry:
        from API.clients.davie.enums import ExportType

        id_, created, updated, nummer, status, substatus, as_is_aanvraag = row
        return AanleveringEntry(
            id=id_,
            created=datetime.fromisoformat(created),
            updated=datetime.fromisoformat(updated),
            nummer=nummer,
            status=AanleveringStatus(status) if status else None,
            substatus=AanleveringSubstatus(substatus) if substatus else None,
            as_is_aanvraag=ExportType(as_is_aanvraag) if as_is_aanvraag else None,
        )

    def save(self, entry: AanleveringEntry) -> None:
        conn = self._get_connection()
        now = datetime.now().isoformat()
        conn.execute(
            """
            INSERT INTO aanleveringen (id, created, updated, nummer, status, substatus, as_is_aanvraag)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                updated=excluded.updated,
                nummer=COALESCE(excluded.nummer, aanleveringen.nummer),
                status=COALESCE(excluded.status, aanleveringen.status),
                substatus=COALESCE(excluded.substatus, aanleveringen.substatus),
                as_is_aanvraag=COALESCE(excluded.as_is_aanvraag, aanleveringen.as_is_aanvraag)
        """,
            (
                entry.id,
                entry.created.isoformat() if entry.created else now,
                now,
                entry.nummer,
                entry.status.value if entry.status else None,
                entry.substatus.value if entry.substatus else None,
                entry.as_is_aanvraag.value if entry.as_is_aanvraag else None,
            ),
        )
        conn.commit()

    def get(self, aanlevering_id: str) -> Optional[AanleveringEntry]:
        conn = self._get_connection()
        cursor = conn.execute(
            "SELECT id, created, updated, nummer, status, substatus, as_is_aanvraag FROM aanleveringen WHERE id=?",
            (aanlevering_id,),
        )
        row = cursor.fetchone()
        return self._row_to_entry(row) if row else None

    def list_resumable(self, resumable_statuses: set[AanleveringStatus]) -> list[AanleveringEntry]:
        conn = self._get_connection()
        placeholders = ",".join("?" for _ in resumable_statuses)
        status_values = [s.value for s in resumable_statuses]
        cursor = conn.execute(
            f"""
            SELECT id, created, updated, nummer, status, substatus, as_is_aanvraag
            FROM aanleveringen
            WHERE status IN ({placeholders})
            ORDER BY updated DESC
        """,
            status_values,
        )
        return [self._row_to_entry(row) for row in cursor.fetchall()]

    def prune(self, max_age_days: int = 7) -> int:
        conn = self._get_connection()
        cutoff = (datetime.now() - timedelta(days=max_age_days)).isoformat()
        terminal_statuses = tuple(
            s.value for s in AanleveringStatus if s in {AanleveringStatus.GEANNULEERD, AanleveringStatus.VERVALLEN}
        )
        terminal_substatuses = tuple(
            s.value
            for s in AanleveringSubstatus
            if s
            in {
                AanleveringSubstatus.AANGEBODEN,
                AanleveringSubstatus.GOEDGEKEURD,
                AanleveringSubstatus.GEFAALD,
                AanleveringSubstatus.AFGEKEURD,
                AanleveringSubstatus.OPGESCHORT,
            }
        )
        cursor = conn.execute(
            """
            DELETE FROM aanleveringen
            WHERE created < ?
            AND (status IN ({}) OR substatus IN ({}))
        """.format(",".join("?" for _ in terminal_statuses), ",".join("?" for _ in terminal_substatuses)),
            (cutoff, *terminal_statuses, *terminal_substatuses),
        )
        conn.commit()
        return cursor.rowcount

    def close(self) -> None:
        if hasattr(self._local, "conn") and self._local.conn is not None:
            self._local.conn.close()
            self._local.conn = None


class DictBackend(PersistenceBackend):
    """In-memory dict backend for testing."""

    def __init__(self):
        self._data: dict[str, AanleveringEntry] = {}
        self._lock = threading.Lock()

    def save(self, entry: AanleveringEntry) -> None:
        with self._lock:
            self._data[entry.id] = entry

    def get(self, aanlevering_id: str) -> Optional[AanleveringEntry]:
        with self._lock:
            return self._data.get(aanlevering_id)

    def list_resumable(self, resumable_statuses: set[AanleveringStatus]) -> list[AanleveringEntry]:
        with self._lock:
            result = [entry for entry in self._data.values() if entry.status in resumable_statuses]
            result.sort(key=lambda e: e.updated or e.created, reverse=True)
            return result

    def prune(self, max_age_days: int = 7) -> int:
        with self._lock:
            cutoff = datetime.now() - timedelta(days=max_age_days)
            terminal_statuses = {AanleveringStatus.GEANNULEERD, AanleveringStatus.VERVALLEN}
            terminal_substatuses = {
                AanleveringSubstatus.AANGEBODEN,
                AanleveringSubstatus.GOEDGEKEURD,
                AanleveringSubstatus.GEFAALD,
                AanleveringSubstatus.AFGEKEURD,
                AanleveringSubstatus.OPGESCHORT,
            }
            to_delete = [
                id_
                for id_, entry in self._data.items()
                if entry.created
                and entry.created < cutoff
                and (entry.status in terminal_statuses or entry.substatus in terminal_substatuses)
            ]
            for id_ in to_delete:
                del self._data[id_]
            return len(to_delete)

    def close(self) -> None:
        pass


class ShelveBackend(PersistenceBackend):
    """Legacy shelve backend for backward compatibility."""

    def __init__(self, db_path: Path, prune_after_days: int = 7):
        import shelve

        self.db_path = db_path
        self.prune_after_days = prune_after_days
        self._shelve = shelve.open(str(db_path), writeback=True)
        self._lock = threading.Lock()

    def save(self, entry: AanleveringEntry) -> None:
        with self._lock:
            now = datetime.now()
            if entry.id not in self._shelve:
                self._shelve[entry.id] = {"created": now}
            self._shelve[entry.id]["updated"] = now
            if entry.nummer:
                self._shelve[entry.id]["nummer"] = entry.nummer
            if entry.status:
                self._shelve[entry.id]["status"] = entry.status
            if entry.substatus:
                self._shelve[entry.id]["substatus"] = entry.substatus
            if entry.as_is_aanvraag:
                self._shelve[entry.id]["as_is_aanvraag"] = entry.as_is_aanvraag
            self._shelve.sync()

    def get(self, aanlevering_id: str) -> Optional[AanleveringEntry]:
        with self._lock:
            data = self._shelve.get(aanlevering_id)
            if not data:
                return None
            return AanleveringEntry(
                id=aanlevering_id,
                created=data.get("created"),
                updated=data.get("updated"),
                nummer=data.get("nummer"),
                status=data.get("status"),
                substatus=data.get("substatus"),
                as_is_aanvraag=data.get("as_is_aanvraag"),
            )

    def list_resumable(self, resumable_statuses: set[AanleveringStatus]) -> list[AanleveringEntry]:
        with self._lock:
            result = []
            for id_, data in self._shelve.items():
                status = data.get("status")
                if status in resumable_statuses:
                    result.append(
                        AanleveringEntry(
                            id=id_,
                            created=data.get("created"),
                            updated=data.get("updated"),
                            nummer=data.get("nummer"),
                            status=status,
                            substatus=data.get("substatus"),
                            as_is_aanvraag=data.get("as_is_aanvraag"),
                        )
                    )
            result.sort(key=lambda e: e.updated or e.created or datetime.min, reverse=True)
            return result

    def prune(self, max_age_days: int = 7) -> int:
        with self._lock:
            cutoff = datetime.now() - timedelta(days=max_age_days)
            terminal_statuses = {AanleveringStatus.GEANNULEERD, AanleveringStatus.VERVALLEN}
            terminal_substatuses = {
                AanleveringSubstatus.AANGEBODEN,
                AanleveringSubstatus.GOEDGEKEURD,
                AanleveringSubstatus.GEFAALD,
                AanleveringSubstatus.AFGEKEURD,
                AanleveringSubstatus.OPGESCHORT,
            }
            to_delete = [
                id_
                for id_, data in self._shelve.items()
                if data.get("created")
                and data["created"] < cutoff
                and (data.get("status") in terminal_statuses or data.get("substatus") in terminal_substatuses)
            ]
            for id_ in to_delete:
                del self._shelve[id_]
            self._shelve.sync()
            return len(to_delete)

    def close(self) -> None:
        self._shelve.close()


def create_persistence_backend(
    backend_type: str = "sqlite",
    db_path: Optional[Path] = None,
    prune_after_days: int = 7,
) -> PersistenceBackend:
    """Factory function to create a persistence backend."""
    if backend_type == "sqlite":
        if db_path is None:
            db_path = Path.cwd() / "config" / "davie_persistence.db"
        return SQLiteBackend(db_path, prune_after_days)
    elif backend_type == "dict":
        return DictBackend()
    elif backend_type == "shelve":
        if db_path is None:
            db_path = Path.cwd() / "shelve"
        return ShelveBackend(db_path, prune_after_days)
    else:
        raise UnknownPersistenceBackendError(backend_type)
