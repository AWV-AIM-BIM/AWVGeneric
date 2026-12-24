from datetime import datetime
from unittest.mock import MagicMock, patch

from API.clients.eminfra.PostitService import PostitService
from API.clients.eminfra.EMInfraDomain import (
    ExpressionDTO,
    LogicalOpEnum,
    OperatorEnum,
)


def _make_service():
    return PostitService(MagicMock())


def test_build_postit_query_both_none():
    service = _make_service()
    q = service._build_postit_query(None, None)
    assert q.selection.expressions == []


def test_build_postit_query_start_only():
    service = _make_service()
    start = datetime(2024, 1, 1)
    with patch("API.clients.eminfra.PostitService.add_expression") as mock_ae:
        service._build_postit_query(start, None)
        mock_ae.assert_called_once()
        assert mock_ae.call_args[0][1] == "startDatum"
        assert mock_ae.call_args[0][2] == OperatorEnum.GTE
        assert mock_ae.call_args[0][3] is start


def test_build_postit_query_end_only():
    service = _make_service()
    end = datetime(2024, 12, 31)
    with patch("API.clients.eminfra.PostitService.add_expression") as mock_ae:
        service._build_postit_query(None, end)
        mock_ae.assert_called_once()
        assert mock_ae.call_args[0][1] == "eindDatum"
        assert mock_ae.call_args[0][2] == OperatorEnum.LTE
        assert mock_ae.call_args[0][3] is end


def test_build_postit_query_both_set_logical_op_and():
    service = _make_service()
    start = datetime(2024, 1, 1)
    end = datetime(2024, 12, 31)
    q = service._build_postit_query(start, end)
    assert len(q.selection.expressions) == 2
    last = q.selection.expressions[-1]
    assert isinstance(last, ExpressionDTO)
    assert last.logicalOp == LogicalOpEnum.AND


def test_build_postit_query_both_set_expressions_empty_skips_logical_op():
    service = _make_service()
    start = datetime(2024, 1, 1)
    end = datetime(2024, 12, 31)
    # Mock add_expression to append nothing, so expressions stays empty
    with patch("API.clients.eminfra.PostitService.add_expression", return_value=None):
        q = service._build_postit_query(start, end)
        assert q.selection.expressions == []
        last = q.selection.expressions[-1] if q.selection.expressions else None
        assert last is None


def test_build_postit_query_both_set_last_not_expression_dto():
    service = _make_service()
    start = datetime(2024, 1, 1)
    end = datetime(2024, 12, 31)
    # Mock add_expression to append a non-ExpressionDTO as the last item
    fake = object()
    with patch("API.clients.eminfra.PostitService.add_expression") as mock_ae:
        mock_ae.side_effect = lambda qd, prop, op, val: qd.selection.expressions.append(fake)
        q = service._build_postit_query(start, end)
        assert q.selection.expressions[-1] is fake
        assert not isinstance(fake, ExpressionDTO)


def test_build_postit_query_returns_query_dto_defaults():
    service = _make_service()
    q = service._build_postit_query(None, None)
    assert q.size == 5
    assert q.from_ == 0
