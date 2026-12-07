from collections.abc import Generator
from datetime import timedelta

from API.clients.eminfra.EMInfraDomain import (
    EventType,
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
from API.clients.eminfra.query_dto_helpers import EventSearchCriteria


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
        criteria: EventSearchCriteria,
    ) -> list[ExpressionDTO]:
        expressions: list[ExpressionDTO] = []

        if criteria.asset_uuid:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="objectId", operator=OperatorEnum.EQ, value=f"{criteria.asset_uuid}")],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if criteria.created_after:
            expressions.append(
                ExpressionDTO(
                    terms=[
                        TermDTO(
                            property="createdOn",
                            operator=OperatorEnum.GTE,
                            value=format_datetime(criteria.created_after),
                        )
                    ],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if criteria.created_before:
            created_before_copy = criteria.created_before + timedelta(days=1)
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

        if criteria.created_by:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="createdBy", operator=OperatorEnum.EQ, value=criteria.created_by.uuid)],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if criteria.event_type:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="eventType", operator=OperatorEnum.EQ, value=str(criteria.event_type))],
                    logicalOp=LogicalOpEnum.AND,
                )
            )

        if criteria.event_context:
            expressions.append(
                ExpressionDTO(
                    terms=[TermDTO(property="contextId", operator=OperatorEnum.EQ, value=criteria.event_context.uuid)],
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

        expressions = self._build_event_search_expressions(criteria)
        query_dto.selection = SelectionDTO(expressions=expressions)
        if isinstance(query_dto.selection, SelectionDTO) and query_dto.selection.expressions:
            first = query_dto.selection.expressions[0]
            if isinstance(first, ExpressionDTO):
                first.logicalOp = None

        url = "core/api/events/search"
        while True:
            json_dict = self.requester.post(url, data=query_dto.json()).json()
            yield from [Event.from_dict(item) for item in json_dict["data"]]
            dto_list_total = json_dict["totalCount"]
            query_dto.from_ = json_dict["from"] + query_dto.size
            if query_dto.from_ >= dto_list_total:
                break
