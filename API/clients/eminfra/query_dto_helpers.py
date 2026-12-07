from dataclasses import dataclass
from datetime import datetime

from API.clients.eminfra.EMInfraDomain import (
    ExpressionDTO,
    TermDTO,
    QueryDTO,
    PagingModeEnum,
    SelectionDTO,
    OperatorEnum,
    LogicalOpEnum,
    BestekCategorieEnum,
    EventType,
    IdentiteitKenmerk,
    EventContext,
)
from .date_helpers import format_datetime


@dataclass
class BestekkoppelingSpec:
    eDelta_besteknummer: str | None = None
    eDelta_dossiernummer: str | None = None
    eDelta_besteknummer_new: str | None = None
    eDelta_dossiernummer_new: str | None = None
    eDelta_besteknummer_old: str | None = None
    eDelta_dossiernummer_old: str | None = None
    start_datetime: datetime = datetime.now()
    end_datetime: datetime | None = None
    categorie: BestekCategorieEnum = BestekCategorieEnum.WERKBESTEK
    insert_index: int = 0


@dataclass
class EventSearchCriteria:
    asset_uuid: str | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None
    created_by: IdentiteitKenmerk | None = None
    event_type: EventType | None = None
    event_context: EventContext | None = None


def add_expression(query_dto, property_name, operator, date_value):
    """Helper function to create and append an ExpressionDTO."""
    date_str = format_datetime(date_value)
    expression = ExpressionDTO(terms=[TermDTO(property=property_name, operator=operator, value=date_str)])
    query_dto.selection.expressions.append(expression)
    return query_dto


def build_query_search_dnblaagspanning(eanNummer: str, assettype_uuid: str) -> QueryDTO:
    return QueryDTO(
        size=100,
        from_=0,
        pagingMode=PagingModeEnum.OFFSET,
        selection=SelectionDTO(
            expressions=[
                ExpressionDTO(
                    terms=[
                        TermDTO(
                            property="eig:b924b988-a3b4-4d0c-aa0e-c69ff503e784:a108fc8a-c522-4469-8410-62f5a0241698",
                            operator=OperatorEnum.EQ,
                            value=f"{eanNummer}",
                        )
                    ]
                ),
                ExpressionDTO(
                    terms=[TermDTO(property="type", operator=OperatorEnum.EQ, value=f"{assettype_uuid}")],
                    logicalOp=LogicalOpEnum.AND,
                ),
                ExpressionDTO(
                    terms=[TermDTO(property="actief", operator=OperatorEnum.EQ, value=True)],
                    logicalOp=LogicalOpEnum.AND,
                ),
            ]
        ),
    )


def build_query_search_energiemeter(energiemeter_naam: str, assettype_uuid: str) -> QueryDTO:
    return QueryDTO(
        size=100,
        from_=0,
        pagingMode=PagingModeEnum.OFFSET,
        selection=SelectionDTO(
            expressions=[
                ExpressionDTO(terms=[TermDTO(property="naam", operator=OperatorEnum.EQ, value=f"{energiemeter_naam}")]),
                ExpressionDTO(
                    terms=[TermDTO(property="type", operator=OperatorEnum.EQ, value=f"{assettype_uuid}")],
                    logicalOp=LogicalOpEnum.AND,
                ),
                ExpressionDTO(
                    terms=[TermDTO(property="actief", operator=OperatorEnum.EQ, value=True)],
                    logicalOp=LogicalOpEnum.AND,
                ),
            ]
        ),
    )


def build_query_search_assettype(assettype_uuid: str) -> QueryDTO:
    return QueryDTO(
        size=100,
        from_=0,
        pagingMode=PagingModeEnum.OFFSET,
        selection=SelectionDTO(
            expressions=[
                ExpressionDTO(terms=[TermDTO(property="type", operator=OperatorEnum.EQ, value=f"{assettype_uuid}")]),
                ExpressionDTO(
                    terms=[TermDTO(property="actief", operator=OperatorEnum.EQ, value=True)],
                    logicalOp=LogicalOpEnum.AND,
                ),
            ]
        ),
    )
