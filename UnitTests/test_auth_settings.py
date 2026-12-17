from API.auth.settings import resolve_settings_path, find_settings_file
from pathlib import Path


def test_resolve_settings_path_absolute():
    p = resolve_settings_path("/tmp/foo")
    assert p == Path("/tmp/foo")


def test_find_settings_file_returns_or_none():
    res = find_settings_file("nonexistent_file_xyz.json")
    assert res is None or res.exists()
