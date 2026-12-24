from datetime import datetime
from unittest.mock import MagicMock, patch

from API.clients.eminfra.PostitService import PostitService


def _make_service():
    return PostitService(MagicMock())


def test_edit_postit_both_dates_validates():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "old"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.validate_dates") as mock_vd,
        patch("API.clients.eminfra.PostitService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        result = service.edit_postit(
            "asset", "postit", start_datum=datetime(2024, 1, 1), eind_datum=datetime(2024, 12, 31)
        )
        mock_vd.assert_called_once()
        assert result == {"ok": True}


def test_edit_postit_no_dates_no_validate():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "old"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.validate_dates") as mock_vd,
        patch("API.clients.eminfra.PostitService.format_datetime") as mock_fd,
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit")
        mock_vd.assert_not_called()
        mock_fd.assert_not_called()


def test_edit_postit_postit_not_found_raises():
    service = _make_service()
    with patch.object(service, "get_postit", return_value=None):
        try:
            service.edit_postit("asset", "postit")
        except ValueError as exc:
            assert "postit not found" in str(exc)
            return
    raise AssertionError("Expected ValueError")


def test_edit_postit_uses_commentaar_when_provided():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "old-comment"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit", commentaar="new-comment")
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["commentaar"] == "new-comment"


def test_edit_postit_uses_actual_commentaar_when_none():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "old-comment"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit")
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["commentaar"] == "old-comment"


def test_edit_postit_uses_start_datum_when_provided():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "c"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime", return_value="fmt-start"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit", start_datum=datetime(2024, 1, 1))
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["startDatum"] == "fmt-start"


def test_edit_postit_uses_actual_start_datum_when_none():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "c"
    postit.startDatum = "actual-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit")
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["startDatum"] == "actual-start"


def test_edit_postit_uses_eind_datum_when_provided():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "c"
    postit.startDatum = "old-start"
    postit.eindDatum = "old-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime", return_value="fmt-end"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit", eind_datum=datetime(2024, 12, 31))
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["eindDatum"] == "fmt-end"


def test_edit_postit_uses_actual_eind_datum_when_none():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "c"
    postit.startDatum = "old-start"
    postit.eindDatum = "actual-end"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime"),
    ):
        resp = MagicMock(status_code=202)
        resp.json.return_value = {"ok": True}
        service.requester.put.return_value = resp
        service.edit_postit("asset", "postit")
        call_args = service.requester.put.call_args
        assert call_args[1]["json"]["eindDatum"] == "actual-end"


def test_edit_postit_non_accepted_raises():
    service = _make_service()
    postit = MagicMock()
    postit.commentaar = "c"
    postit.startDatum = "s"
    postit.eindDatum = "e"
    with (
        patch.object(service, "get_postit", return_value=postit),
        patch("API.clients.eminfra.PostitService.format_datetime", side_effect=lambda d: f"fmt:{d}"),
    ):
        service.requester.put.return_value = MagicMock(status_code=400, content=b"error")
        try:
            service.edit_postit("asset", "postit")
        except ProcessLookupError:
            return
    raise AssertionError("Expected ProcessLookupError")
