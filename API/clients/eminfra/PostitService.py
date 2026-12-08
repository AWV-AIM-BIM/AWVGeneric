import logging
from datetime import datetime
from collections.abc import Generator

from API.clients.eminfra.EMInfraDomain import (
    PostitDTO,
    QueryDTO,
    PagingModeEnum,
    SelectionDTO,
    OperatorEnum,
    LogicalOpEnum,
    ExpressionDTO,
)
from API.clients.eminfra.date_helpers import validate_dates, format_datetime
from API.clients.eminfra.query_dto_helpers import add_expression
from API.constants.http import HTTP_OK, HTTP_ACCEPTED

logger = logging.getLogger(__name__)


class PostitService:
    def __init__(self, requester):
        self.requester = requester

    def _build_postit_query(
        self,
        start_datum: datetime | None,
        eind_datum: datetime | None,
    ) -> QueryDTO:
        query_dto = QueryDTO(size=5, from_=0, pagingMode=PagingModeEnum.OFFSET, selection=SelectionDTO(expressions=[]))
        if start_datum:
            add_expression(query_dto, "startDatum", OperatorEnum.GTE, start_datum)
        if eind_datum:
            add_expression(query_dto, "eindDatum", OperatorEnum.LTE, eind_datum)
        if (
            start_datum
            and eind_datum
            and query_dto.selection is not None
            and isinstance(query_dto.selection, SelectionDTO)
            and query_dto.selection.expressions
        ):
            sel = query_dto.selection
            last = sel.expressions[-1]
            if isinstance(last, ExpressionDTO):
                last.logicalOp = LogicalOpEnum.AND
        return query_dto

    def search_postits_generator(
        self, asset_uuid: str, start_datum: datetime | None = None, eind_datum: datetime | None = None
    ) -> Generator[PostitDTO] | None:
        """
        Search postits of an asset.
        """
        query_dto = self._build_postit_query(start_datum, eind_datum)
        url = f"core/api/assets/{asset_uuid}/postits/search"
        while True:
            json_dict = self.requester.post(url, data=query_dto.json()).json()
            yield from [PostitDTO.from_dict(item) for item in json_dict["data"]]
            dto_list_total = json_dict["totalCount"]
            query_dto.from_ = json_dict["from"] + query_dto.size
            if query_dto.from_ >= dto_list_total:
                break

    def get_postit(self, asset_uuid: str, postit_uuid: str) -> PostitDTO | None:
        """
        Search one postit of an asset.

        :param asset_uuid: asset uuid
        :type asset_uuid: str
        :param postit_uuid: postit_uuid
        :type postit_uuid: str
        :return: PostitDTO or None
        """
        url = f"core/api/assets/{asset_uuid}/postits/{postit_uuid}"

        response = self.requester.get(url)
        if response.status_code != HTTP_OK:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))
        return PostitDTO.from_dict(response.json())

    def add_postit(self, asset_uuid: str, commentaar: str, start_datum: datetime, eind_datum: datetime) -> dict:
        """
        Add postit to an asset.

        :param asset_uuid: asset uuid
        :param commentaar: comment
        :param start_datum: start date of the postit
        :param eind_datum: end date of the postit
        :return: dict
        """
        validate_dates(start_datetime=start_datum, end_datetime=eind_datum)

        startDatum_str = format_datetime(start_datum)
        eindDatum_str = format_datetime(eind_datum)

        json_body = {"commentaar": commentaar, "startDatum": startDatum_str, "eindDatum": eindDatum_str}

        url = f"core/api/assets/{asset_uuid}/postits"
        response = self.requester.post(url, json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))
        return response.json()

    def edit_postit(
        self,
        asset_uuid: str,
        postit_uuid: str,
        commentaar: str | None = None,
        start_datum: datetime | None = None,
        eind_datum: datetime | None = None,
    ) -> dict:
        """
        Edit postit of an asset.
        Although mandatory in the API Call, the parameters commentaar, startDatum and eindDatum are optional.
        When missing, the actual values are used

        Also used to perform a safe-delete, by altering only the parameter eindDatum.

        :param asset_uuid: asset
        :param postit_uuid: postit_uuid
        :param commentaar: comment
        :param start_datum: start date of the postit
        :param eind_datum: end date of the postit
        :return: dict
        """
        if start_datum and eind_datum:
            validate_dates(start_datetime=start_datum, end_datetime=eind_datum)

        actual_postit = self.get_postit(asset_uuid=asset_uuid, postit_uuid=postit_uuid)
        if actual_postit is None:
            raise ValueError("postit not found")  # noqa: TRY003
        actual_commentaar = actual_postit.commentaar
        actual_startDatum = actual_postit.startDatum
        actual_eindDatum = actual_postit.eindDatum

        json_body = {"commentaar": commentaar if commentaar else actual_commentaar}

        if start_datum:
            startDatum_str = format_datetime(start_datum)
            json_body["startDatum"] = startDatum_str
        else:
            json_body["startDatum"] = actual_startDatum

        if eind_datum:
            eindDatum_str = format_datetime(eind_datum)
            json_body["eindDatum"] = eindDatum_str
        else:
            json_body["eindDatum"] = actual_eindDatum

        url = f"core/api/assets/{asset_uuid}/postits/{postit_uuid}"
        response = self.requester.put(url, json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))
        return response.json()

    def remove_postit(self, asset_uuid: str, postit_uuid: str) -> dict:
        """
        Remove postit of an asset.

        :param asset_uuid: asset uuid
        :param postit_uuid: postit_uuid
        :return: dict
        """
        json_body = {"uuids": [f"{postit_uuid}"]}

        url = f"core/api/assets/{asset_uuid}/postits/ops/remove"
        response = self.requester.put(url, json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))
        return response
