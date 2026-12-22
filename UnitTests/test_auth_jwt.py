from API.auth.jwt import JWTRequester


def test_modify_kwargs_for_files_removes_content_type():
    r = object.__new__(JWTRequester)
    kwargs = {"files": "x", "headers": {"Content-Type": "application/json"}}
    res = r.modify_kwargs_for_files(kwargs)
    assert "Content-Type" not in res["headers"]


def test_modify_kwargs_for_files_no_headers_does_not_fail():
    r = object.__new__(JWTRequester)
    kwargs = {"files": "x"}
    res = r.modify_kwargs_for_files(kwargs)
    assert res == {"files": "x"}


def test_modify_kwargs_for_files_no_files_does_not_remove_content_type():
    r = object.__new__(JWTRequester)
    kwargs = {"headers": {"Content-Type": "application/json"}}
    res = r.modify_kwargs_for_files(kwargs)
    assert res["headers"]["Content-Type"] == "application/json"


def test_modify_kwargs_for_files_content_type_not_in_headers_does_not_fail():
    r = object.__new__(JWTRequester)
    kwargs = {"files": "x", "headers": {"Accept": "application/json"}}
    res = r.modify_kwargs_for_files(kwargs)
    assert res["headers"] == {"Accept": "application/json"}


def test_modify_kwargs_for_files_empty_kwargs():
    r = object.__new__(JWTRequester)
    kwargs = {}
    res = r.modify_kwargs_for_files(kwargs)
    assert res == {}


def test_ensure_headers_creates_empty_headers_when_missing():
    r = object.__new__(JWTRequester)
    kwargs = JWTRequester._ensure_headers(r, {})
    assert kwargs["headers"] == {}


def test_ensure_headers_preserves_existing_headers():
    r = object.__new__(JWTRequester)
    kwargs = {"headers": {"Authorization": "Bearer token"}}
    res = JWTRequester._ensure_headers(r, kwargs)
    assert res["headers"] == {"Authorization": "Bearer token"}


def test_ensure_headers_case_sensitive():
    r = object.__new__(JWTRequester)
    kwargs = {"HEADERS": {"X-Custom": "value"}}
    res = JWTRequester._ensure_headers(r, kwargs)
    assert "headers" in res
    assert res["headers"] == {}
    assert "HEADERS" in res


def test_apply_bearer_headers_empty_headers():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({}, "tok-123")
    assert headers["accept"] == "application/json"
    assert headers["authorization"] == "Bearer tok-123"
    assert headers["Content-Type"] == "application/vnd.awv.eminfra.v1+json"


def test_apply_bearer_headers_accept_appended_when_non_empty():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({"accept": "text/csv"}, "tok-123")
    assert headers["accept"] == "text/csv, application/json"
    assert headers["authorization"] == "Bearer tok-123"


def test_apply_bearer_headers_accept_empty_string_replaced():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({"accept": ""}, "tok-123")
    assert headers["accept"] == "application/json"


def test_apply_bearer_headers_accept_none_left_untouched():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({"accept": None}, "tok-123")
    assert headers["accept"] is None
    assert headers["authorization"] == "Bearer tok-123"


def test_apply_bearer_headers_existing_content_type_preserved():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({"Content-Type": "custom/type"}, "tok-123")
    assert headers["Content-Type"] == "custom/type"


def test_apply_bearer_headers_content_type_none_replaced():
    r = object.__new__(JWTRequester)
    headers = r._apply_bearer_headers({"Content-Type": None}, "tok-123")
    assert headers["Content-Type"] == "application/vnd.awv.eminfra.v1+json"
