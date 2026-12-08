from API.auth.jwt import JWTRequester


def test_modify_kwargs_for_files_removes_content_type():
    r = object.__new__(JWTRequester)
    kwargs = {"files": "x", "headers": {"Content-Type": "application/json"}}
    res = r.modify_kwargs_for_files(kwargs)
    assert "Content-Type" not in res["headers"]


def test_ensure_headers():
    r = object.__new__(JWTRequester)
    kwargs = JWTRequester._ensure_headers(r, {})
    assert kwargs["headers"] == {}