from API.auth.cookie import CookieRequester


def test_cookie_requester_init():
    r = CookieRequester(cookie="testcookie", first_part_url="https://example.com/")
    assert r.cookie == "testcookie"
    assert "Cookie" in r.headers


def test_cookie_modify_kwargs_none_accept():
    kwargs = {"headers": {"accept": None}}
    res = CookieRequester.modify_kwargs_for_bearer_token(kwargs)
    assert res["headers"]["accept"] == "application/json"


def test_cookie_modify_kwargs_existing_accept():
    kwargs = {"headers": {"accept": "text/plain"}}
    res = CookieRequester.modify_kwargs_for_bearer_token(kwargs)
    assert res["headers"]["accept"] == "text/plain, application/json"
