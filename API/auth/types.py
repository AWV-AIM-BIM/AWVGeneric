"""TypedDict definitions for settings (optional typing only)."""

from typing import TypedDict


class JWTSettings(TypedDict, total=False):
    key_path: str
    client_id: str


class CertSettings(TypedDict, total=False):
    cert_path: str
    key_path: str
    client_id: str


class CookieSettings(TypedDict, total=False):
    cookie: str


class AuthSettings(TypedDict, total=False):
    JWT: dict[str, JWTSettings]
    CERT: dict[str, CertSettings]
    COOKIE: dict[str, CookieSettings]


class AWVSettings(TypedDict, total=False):
    authentication: AuthSettings
    sharepoint: dict
