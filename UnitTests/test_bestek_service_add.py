from unittest.mock import MagicMock, patch

from API.clients.eminfra.BestekService import BestekService
from API.clients.eminfra.query_dto_helpers import BestekkoppelingSpec


def _make_spec(**overrides):
    spec = BestekkoppelingSpec()
    for key, value in overrides.items():
        setattr(spec, key, value)
    return spec


def _make_service():
    return BestekService(MagicMock())


def test_add_bestekkoppeling_by_uuid_both_none_raises():
    service = _make_service()
    spec = _make_spec(eDelta_besteknummer=None, eDelta_dossiernummer=None)
    try:
        service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
    except ValueError as exc:
        assert "Exactly one" in str(exc)
        return
    raise AssertionError("Expected ValueError")


def test_add_bestekkoppeling_by_uuid_both_set_raises():
    service = _make_service()
    spec = _make_spec(eDelta_besteknummer="bestek-1", eDelta_dossiernummer="dossier-1")
    try:
        service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
    except ValueError as exc:
        assert "Exactly one" in str(exc)
        return
    raise AssertionError("Expected ValueError")


def test_add_bestekkoppeling_by_uuid_besteknummer_path():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer="bestek-1",
        eDelta_dossiernummer=None,
        start_datetime="2024-01-01",
        end_datetime=None,
        categorie="WERKBESTEK",
        insert_index=0,
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref) as mock_gbr,
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[]) as mock_gbk,
        patch.object(service, "change_bestekkoppelingen_by_uuid") as mock_c,
        patch("API.clients.eminfra.BestekService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
        patch("API.clients.eminfra.BestekService.BestekKoppeling") as mock_bk,
    ):
        result = service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        mock_gbr.assert_called_once_with(eDelta_besteknummer="bestek-1")
        mock_c.assert_called_once()
        assert result is mock_c.return_value


def test_add_bestekkoppeling_by_uuid_dossiernummer_path():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer=None,
        eDelta_dossiernummer="dossier-1",
        start_datetime="2024-01-01",
        end_datetime=None,
        categorie="WERKBESTEK",
        insert_index=0,
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref) as mock_gbr,
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[]) as mock_gbk,
        patch.object(service, "change_bestekkoppelingen_by_uuid") as mock_c,
        patch("API.clients.eminfra.BestekService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
        patch("API.clients.eminfra.BestekService.BestekKoppeling") as mock_bk,
    ):
        result = service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        mock_gbr.assert_called_once_with(eDelta_dossiernummer="dossier-1")
        mock_c.assert_called_once()


def test_add_bestekkoppeling_by_uuid_new_bestekref_none_raises():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer="bestek-1",
        eDelta_dossiernummer=None,
        start_datetime="2024-01-01",
        end_datetime=None,
        categorie="WERKBESTEK",
        insert_index=0,
    )
    with (
        patch.object(service, "get_bestekref", return_value=None),
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[]),
        patch("API.clients.eminfra.BestekService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
    ):
        try:
            service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        except ValueError as exc:
            assert "new_bestekRef is required" in str(exc)
            return
    raise AssertionError("Expected ValueError")


def test_add_bestekkoppeling_by_uuid_matching_exists_returns_none():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer="bestek-1",
        eDelta_dossiernummer=None,
        start_datetime="2024-01-01",
        end_datetime=None,
        categorie="WERKBESTEK",
        insert_index=0,
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    existing = MagicMock()
    existing.bestekRef = MagicMock()
    existing.bestekRef.get = MagicMock(return_value="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[existing]),
        patch.object(service, "change_bestekkoppelingen_by_uuid") as mock_c,
        patch("API.clients.eminfra.BestekService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
        patch("API.clients.eminfra.BestekService.BestekKoppeling") as mock_bk,
    ):
        result = service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        assert result is None
        mock_c.assert_not_called()
        mock_bk.assert_not_called()


def test_add_bestekkoppeling_by_uuid_no_match_creates_and_inserts():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer="bestek-1",
        eDelta_dossiernummer=None,
        start_datetime="2024-01-01",
        end_datetime=None,
        categorie="WERKBESTEK",
        insert_index=2,
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    new_koppeling = MagicMock()
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[]),
        patch.object(service, "change_bestekkoppelingen_by_uuid") as mock_c,
        patch("API.clients.eminfra.BestekService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
        patch("API.clients.eminfra.BestekService.BestekKoppeling", return_value=new_koppeling) as mock_bk,
    ):
        result = service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        mock_bk.assert_called_once()
        captured_list = mock_c.call_args[0][1]
        assert new_koppeling in captured_list
        mock_c.assert_called_once_with("asset-uuid", captured_list)
        assert result is mock_c.return_value


def test_add_bestekkoppeling_by_uuid_end_datetime_formatted():
    service = _make_service()
    spec = _make_spec(
        eDelta_besteknummer="bestek-1",
        eDelta_dossiernummer=None,
        start_datetime="2024-01-01",
        end_datetime="2025-01-01",
        categorie="WERKBESTEK",
        insert_index=0,
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "get_bestekkoppeling_by_uuid", return_value=[]),
        patch.object(service, "change_bestekkoppelingen_by_uuid"),
        patch("API.clients.eminfra.BestekService.format_datetime") as mock_fmt,
        patch("API.clients.eminfra.BestekService.BestekKoppeling") as mock_bk,
    ):
        service.add_bestekkoppeling_by_uuid("asset-uuid", spec)
        # format_datetime called for start and end
        assert mock_fmt.call_count == 2


# ---------- replace_bestekkoppeling_by_uuid ----------


def _make_specs(old_overrides=None, new_overrides=None):
    old = _make_spec(**(old_overrides or {}))
    new = _make_spec(**(new_overrides or {}))
    return old, new


def test_replace_bestekkoppeling_by_uuid_old_both_none_raises():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": None, "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    try:
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
    except ValueError as exc:
        assert "At least one" in str(exc)
        return
    raise AssertionError("Expected ValueError")


def test_replace_bestekkoppeling_by_uuid_new_both_none_raises():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": None, "eDelta_dossiernummer": None},
    )
    with (
        patch.object(service, "get_bestekref", return_value=MagicMock(uuid="ref-uuid")),
        patch.object(service, "end_bestekkoppeling_by_uuid"),
    ):
        try:
            service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        except ValueError as exc:
            assert "At least one" in str(exc)
            return
    raise AssertionError("Expected ValueError")


def test_replace_bestekkoppeling_by_uuid_old_besteknummer_path():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref) as mock_gbr,
        patch.object(service, "end_bestekkoppeling_by_uuid") as mock_end,
        patch.object(service, "add_bestekkoppeling_by_uuid") as mock_add,
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_gbr.assert_called_once_with(eDelta_besteknummer="old-bestek")
        mock_end.assert_called_once()
        assert mock_end.call_args.kwargs["bestek_ref_uuid"] == "ref-uuid"
        mock_add.assert_called_once_with(asset_uuid="asset-uuid", spec=spec_new)


def test_replace_bestekkoppeling_by_uuid_old_dossiernummer_path():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": None, "eDelta_dossiernummer": "old-dossier"},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref) as mock_gbr,
        patch.object(service, "end_bestekkoppeling_by_uuid"),
        patch.object(service, "add_bestekkoppeling_by_uuid"),
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_gbr.assert_called_once_with(eDelta_dossiernummer="old-dossier")


def test_replace_bestekkoppeling_by_uuid_old_end_datetime_used():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None, "end_datetime": "2024-06-01"},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "end_bestekkoppeling_by_uuid") as mock_end,
        patch.object(service, "add_bestekkoppeling_by_uuid"),
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_end.assert_called_once_with(
            asset_uuid="asset-uuid",
            bestek_ref_uuid="ref-uuid",
            end_datetime="2024-06-01",
        )


def test_replace_bestekkoppeling_by_uuid_new_start_datetime_used_as_end():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None, "start_datetime": "2024-07-01"},
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "end_bestekkoppeling_by_uuid") as mock_end,
        patch.object(service, "add_bestekkoppeling_by_uuid"),
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_end.assert_called_once_with(
            asset_uuid="asset-uuid",
            bestek_ref_uuid="ref-uuid",
            end_datetime="2024-07-01",
        )


def test_replace_bestekkoppeling_by_uuid_bestekref_none_uses_empty_string():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    with (
        patch.object(service, "get_bestekref", return_value=None),
        patch.object(service, "end_bestekkoppeling_by_uuid") as mock_end,
        patch.object(service, "add_bestekkoppeling_by_uuid"),
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_end.assert_called_once()
        assert mock_end.call_args.kwargs["bestek_ref_uuid"] == ""


def test_replace_bestekkoppeling_by_uuid_calls_add_with_spec_new():
    service = _make_service()
    spec_old, spec_new = _make_specs(
        {"eDelta_besteknummer": "old-bestek", "eDelta_dossiernummer": None},
        {"eDelta_besteknummer": "new-bestek", "eDelta_dossiernummer": None},
    )
    bestek_ref = MagicMock(uuid="ref-uuid")
    with (
        patch.object(service, "get_bestekref", return_value=bestek_ref),
        patch.object(service, "end_bestekkoppeling_by_uuid"),
        patch.object(service, "add_bestekkoppeling_by_uuid") as mock_add,
    ):
        service.replace_bestekkoppeling_by_uuid("asset-uuid", spec_old, spec_new)
        mock_add.assert_called_once_with(asset_uuid="asset-uuid", spec=spec_new)
