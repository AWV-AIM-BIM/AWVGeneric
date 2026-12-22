from datetime import datetime
from pathlib import Path

import pytest

from API.clients.davie.enums import AanleveringStatus
from API.clients.davie.exceptions import UnknownPersistenceBackendError
from API.clients.davie.persistence import (
    AanleveringEntry,
    DictBackend,
    ShelveBackend,
    SQLiteBackend,
    create_persistence_backend,
)


def test_create_sqlite_backend_with_explicit_path(tmp_path):
    backend = create_persistence_backend("sqlite", tmp_path / "davie.db", prune_after_days=3)
    assert isinstance(backend, SQLiteBackend)
    assert backend.db_path == tmp_path / "davie.db"
    assert backend.prune_after_days == 3


def test_create_sqlite_backend_default_path():
    backend = create_persistence_backend("sqlite")
    assert isinstance(backend, SQLiteBackend)
    assert backend.db_path == Path.cwd() / "config" / "davie_persistence.db"
    assert backend.prune_after_days == 7
    backend.close()


def test_create_dict_backend():
    backend = create_persistence_backend("dict")
    assert isinstance(backend, DictBackend)
    backend.close()


def test_create_shelve_backend_with_explicit_path(tmp_path):
    backend = create_persistence_backend("shelve", tmp_path / "davie_shelve", prune_after_days=5)
    assert isinstance(backend, ShelveBackend)
    assert backend.db_path == tmp_path / "davie_shelve"
    assert backend.prune_after_days == 5


def test_create_shelve_backend_default_path():
    backend = create_persistence_backend("shelve")
    assert isinstance(backend, ShelveBackend)
    assert backend.db_path == Path.cwd() / "shelve"
    assert backend.prune_after_days == 7
    backend.close()


def test_create_unknown_backend_raises():
    with pytest.raises(UnknownPersistenceBackendError, match="Unknown persistence backend"):
        create_persistence_backend("invalid-backend")


def test_shelve_backend_save_and_get_roundtrip(tmp_path):
    backend = create_persistence_backend("shelve", tmp_path / "davie_shelve")
    now = datetime.now()
    backend.save(
        AanleveringEntry(
            id="entry-1",
            created=now,
            updated=now,
            nummer="DA-1",
            status=AanleveringStatus.IN_OPMAAK,
        )
    )
    loaded = backend.get("entry-1")
    assert loaded is not None
    assert loaded.nummer == "DA-1"
    assert loaded.status == AanleveringStatus.IN_OPMAAK
    backend.close()
