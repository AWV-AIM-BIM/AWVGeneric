from API.auth.factory import RequesterFactory
from API.auth.enums import AuthType, Environment
from API.auth.authenticator import AWVAppAuthenticator


def test_requester_factory_get_first_part_url():
    url = RequesterFactory._get_first_part_url(Environment.PRD)
    assert url.startswith("https://")


def test_authenticator_methods_exist():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="test")
    assert hasattr(auth, "eminfra")
    assert hasattr(auth, "sngateway")
    assert hasattr(auth, "emson")
    assert hasattr(auth, "locatieservices2")
    assert hasattr(auth, "fs")
    assert hasattr(auth, "onedrive")
    assert hasattr(auth, "create_requester")


def test_authenticator_create_requester_cookie():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="abc123")
    requester = auth.create_requester()
    assert requester is not None
    assert hasattr(requester, "cookie")


def test_authenticator_get_requester_cached():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="abc123")
    r1 = auth.get_requester()
    r2 = auth.get_requester()
    assert r1 is r2


def test_authenticator_create_requester_service_path():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="abc123")
    requester = auth.create_requester(service_path="/extra")
    assert "/extra" in requester.first_part_url


def test_authenticator_methods_create_clients():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="abc123")
    assert auth.eminfra() is not None
    assert auth.sngateway() is not None
    assert auth.emson() is not None
    assert auth.locatieservices2() is not None
    assert auth.fs() is not None


def test_authenticator_init_stores_fields():
    auth = AWVAppAuthenticator(
        env=Environment.TEI, auth_type=AuthType.COOKIE, cookie="c", settings_filename="s.json", foo=1
    )
    assert auth.env == Environment.TEI
    assert auth.auth_type == AuthType.COOKIE
    assert auth.cookie == "c"
    assert auth.settings_filename == "s.json"
    assert auth._kwargs == {"foo": 1}
    assert auth._requester is None


def test_authenticator_onedrive_sharepoint_exist():
    auth = AWVAppAuthenticator(env=Environment.PRD, auth_type=AuthType.COOKIE, cookie="abc123")
    assert callable(auth.onedrive)
    assert callable(auth.sharepoint)
