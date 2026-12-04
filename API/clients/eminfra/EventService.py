from collections.abc import Generator
from datetime import datetime, timedelta

from API.clients.eminfra.EMInfraDomain import (
    EventType,
    IdentiteitKenmerk,
    EventContext,
    Event,
    QueryDTO,
    SelectionDTO,
    PagingModeEnum,
    ExpressionDTO,
    TermDTO,
    OperatorEnum,
    LogicalOpEnum,
)
from API.clients.eminfra.date_helpers import format_datetime
from API.clients.eminfra.quero_dto_helpers import EventSearchCriteria


MSG_EVENT_ONE_PARAM_REQUIRED = "At least one parameter must be provided."


class EventService:
    def __init__(self, requester):
        self.requester = requester

    def get_all_eventtypes_generator(self) -> Generator[EventType]:
        url = "core/api/events/eventtypes"
        json_dict = self.requester.get(url).json()
        yield from [EventType.from_dict(item) for item in json_dict["data"]]

    def search_eventcontexts_generator(self, omschrijving: str) -> Generator[EventContext]:
        """
        Search all events linked to a specific context. For example aanlevering DA-2025-00001
        """
        query_dto = QueryDTO(
            size=100,
            from_=0,
            orderByProperty="omschrijving",
            pagingMode=PagingModeEnum.OFFSET,
            selection=SelectionDTO(
                expressions=[
                    ExpressionDTO(
                        terms=[
                            TermDTO(
                                property="omschrijving",
                                operator=OperatorEnum.CONTAINS,
                                value=f"{omschrijving}",
                                logicalOp=None,
                            )
                        ],
                        logicalOp=None,
                    )
                ]
            ),
        )
        url = "core/api/eventcontexts/search"
        while True:
            json_dict = self.requester.post(url, data=query_dto.json()).json()
            yield from [EventContext.from_dict(item) for item in json_dict["data"]]
            dto_list_total = json_dict["totalCount"]
            query_dto.from_ = json_dict["from"] + query_dto.size
            if query_dto.from_ >= dto_list_total:
                break

    def _build_event_search_expressions(
        self,
        asset_uuid: str | None,
        created_after: datetime | None,
        created_before: datetime | None,
        created_by: IdentiteitKenmerk | None,
        event_type: EventType | None,
        event_context: EventContext | None,
    ) -> list[ExpressionDTO]:
        expressions: list[ExpressionDTO] = []

        if asset_uuid:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="objectId", operator=OperatorEnum.EQ, value=f"{asset_uuid}")],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if created_after:
            expressions.append(
                ExpressionDTO(
                    terms=[
                        TermDTO(property="createdOn", operator=OperatorEnum.GTE, value=format_datetime(created_after))
                    ],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if created_before:
            created_before_copy = created_before + timedelta(days=1)
            expressions.append(
                ExpressionDTO(
                    terms=[
                        TermDTO(
                            property="createdOn", operator=OperatorEnum.LT, value=format_datetime(created_before_copy)
                        )
                    ],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if created_by:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="createdBy", operator=OperatorEnum.EQ, value=created_by.uuid)],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if event_type:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="type", operator=OperatorEnum.EQ, value=event_type.name)],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if event_context:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="contextId", operator=OperatorEnum.EQ, value=event_context.uuid)],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        return expressions

    def search_events_by_uuid_generator(
        self,
        criteria: EventSearchCriteria,
    ) -> Generator[Event]:
        """
        Search the history of em-infra, called events
        Parameters created_before and created_after have type datetime, but the API only takes into account the datum,
         and not the hours.
        Additional postprocessing filtering outside the function is required to narrow down the events to
         a more restricted time range.
        """
        if all(
            p is None
            for p in (
                criteria.asset_uuid,
                criteria.created_after,
                criteria.created_before,
                criteria.created_by,
                criteria.event_type,
                criteria.event_context,
            )
        ):
            raise ValueError(MSG_EVENT_ONE_PARAM_REQUIRED)

        query_dto = QueryDTO(
            size=100, from_=0, pagingMode=PagingModeEnum.OFFSET, selection=SelectionDTO(expressions=[])
        )

        expressions = self._build_event_search_expressions(
            criteria.asset_uuid,
            criteria.created_after,
            criteria.created_before,
            criteria.created_by,
            criteria.event_type,
            criteria.event_context,
        )
        query_dto.selection.expressions = expressions
        if query_dto.selection.expressions:
            query_dto.selection.expressions[0].logicalOp = None

        url = "core/api/events/search"
        while True:
            json_dict = self.requester.post(url, data=query_dto.json()).json()
            yield from [Event.from_dict(item) for item in json_dict["data"]]
            dto_list_total = json_dict["totalCount"]
            query_dto.from_ = json_dict["from"] + query_dto.size
            if query_dto.from_ >= dto_list_total:
                break
