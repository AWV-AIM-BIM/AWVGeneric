from unittest.mock import MagicMock, patch

from API.clients.eminfra.AssetService import AssetService
from API.clients.eminfra.EMInfraDomain import AssetDTO
from UnitTests.helpers.mock_requester import MockRequester, MockResponse


def _search_json(parent_type, parent_uuid):
    return {
        "data": [
            {
                "parent": {
                    "_type": parent_type,
                    "uuid": parent_uuid,
                }
            }
        ]
    }


def _make_asset(uuid):
    return AssetDTO(
        links=[],
        _type="installatie",
        uuid=uuid,
        createdOn="2020-01-01T00:00:00",
        modifiedOn="2020-01-01T00:00:00",
        actief=True,
    )


def test_search_parent_asset_by_uuid_no_data_returns_none():
    requester = MockRequester({"POST:core/api/assets/search": MockResponse(status_code=200, json_data={"data": []})})
    service = AssetService(requester)
    assert service.search_parent_asset_by_uuid("uuid-1") is None


def test_search_parent_asset_by_uuid_no_parent_returns_none():
    requester = MockRequester({"POST:core/api/assets/search": MockResponse(status_code=200, json_data={"data": [{}]})})
    service = AssetService(requester)
    assert service.search_parent_asset_by_uuid("uuid-1") is None


def test_search_parent_asset_by_uuid_installatie_returns_asset():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("installatie", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    expected = MagicMock()
    with patch.object(service, "get_asset_by_uuid", return_value=expected) as mock_get:
        result = service.search_parent_asset_by_uuid("uuid-1")
        mock_get.assert_called_once_with(asset_uuid="parent-uuid")
        assert result is expected


def test_search_parent_asset_by_uuid_onderdeel_returns_asset():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("onderdeel", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    expected = MagicMock()
    with patch.object(service, "get_asset_by_uuid", return_value=expected) as mock_get:
        result = service.search_parent_asset_by_uuid("uuid-1")
        mock_get.assert_called_once_with(asset_uuid="parent-uuid")
        assert result is expected


def test_search_parent_asset_by_uuid_beheerobject_returns_beheerobject():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("beheerobject", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    expected = MagicMock()
    with patch("API.clients.eminfra.AssetService.BeheerobjectService.get_beheerobject", return_value=expected):
        result = service.search_parent_asset_by_uuid("uuid-1")
        assert result is expected


def test_search_parent_asset_by_uuid_unexpected_type_raises():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("weirdtype", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    try:
        service.search_parent_asset_by_uuid("uuid-1")
    except ValueError:
        return
    raise AssertionError("Expected ValueError")


def test_search_parent_asset_by_uuid_recursive_returns_final_parent():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("installatie", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    first_parent = _make_asset("parent-uuid")
    grandparent = _make_asset("grand-uuid")
    with (
        patch.object(service, "get_asset_by_uuid", return_value=first_parent),
        patch.object(service, "search_parent_asset", return_value=grandparent),
    ):
        result = service.search_parent_asset_by_uuid("uuid-1", recursive=True)
        assert result is grandparent


def test_search_parent_asset_by_uuid_recursive_return_all_parents():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("installatie", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    first_parent = _make_asset("parent-uuid")
    grandparent = _make_asset("grand-uuid")
    with (
        patch.object(service, "get_asset_by_uuid", return_value=first_parent),
        patch.object(service, "search_parent_asset", return_value=[grandparent]),
    ):
        result = service.search_parent_asset_by_uuid("uuid-1", recursive=True, return_all_parents=True)
        assert result == [first_parent, grandparent]


def test_search_parent_asset_by_uuid_recursive_not_return_all_parents():
    requester = MockRequester(
        {
            "POST:core/api/assets/search": MockResponse(
                status_code=200, json_data=_search_json("installatie", "parent-uuid")
            )
        }
    )
    service = AssetService(requester)
    first_parent = _make_asset("parent-uuid")
    second_parent = _make_asset("second-uuid")
    with (
        patch.object(service, "get_asset_by_uuid", return_value=first_parent),
        patch.object(service, "search_parent_asset", return_value=[second_parent]),
    ):
        result = service.search_parent_asset_by_uuid("uuid-1", recursive=True, return_all_parents=False)
        assert result is second_parent
