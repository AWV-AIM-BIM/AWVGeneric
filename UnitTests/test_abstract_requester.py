from API.auth.abstract_requester import AbstractRequester


class Dummy(AbstractRequester):
    def __init__(self):
        super().__init__(first_part_url="https://example.com/", retries=2)


def test_abstract_requester_init_bad_retries():
    import pytest

    with pytest.raises(ValueError):
        AbstractRequester.__init__(Dummy(), first_part_url="https://example.com/", retries=0)


def test_abstract_requester_error_details_json():
    class R:
        def json(self):
            return {"message": "boom"}

    d = AbstractRequester.__new__(AbstractRequester)
    res = d._get_error_details_from_response(R())
    assert res == "boom"


def test_abstract_requester_error_details_none():
    d = AbstractRequester.__new__(AbstractRequester)
    res = d._get_error_details_from_response(None)
    assert res is None
