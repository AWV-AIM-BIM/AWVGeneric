from API.auth.enums import Environment, AuthType


def test_enums_members():
    assert Environment.PRD.value == ("prd",)
    assert AuthType.COOKIE.value == "cookie"
