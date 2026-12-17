from API.auth.abstract_requester import AbstractRequester


def test_abstract_requester_retries_validation():
    try:
        AbstractRequester(retries=0)
        raised = False
    except ValueError:
        raised = True
    assert raised


def test_abstract_requester_first_part_url():
    r = AbstractRequester(first_part_url="https://example.com/")
    assert r.first_part_url == "https://example.com/"
