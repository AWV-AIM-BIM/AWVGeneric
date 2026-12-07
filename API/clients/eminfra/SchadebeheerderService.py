import logging
from API.clients.eminfra.EMInfraDomain import (
    SchadebeheerderKenmerk,
    QueryDTO,
    PagingModeEnum,
    SelectionDTO,
    ExpressionDTO,
    TermDTO,
    OperatorEnum,
    AssetDTO,
)
from API.clients.eminfra.KenmerkService import KenmerkService
from API.constants.http import HTTP_OK


logger = logging.getLogger(__name__)


class SchadebeheerderService:
    def __init__(self, requester):
        self.requester = requester
        self.SCHADEBEHEERDER_UUID = "d911dc02-f214-4f64-9c46-720dbdeb0d02"

    def get_schadebeheerder(self, asset: AssetDTO | None = None) -> SchadebeheerderKenmerk | None:
        if asset is None:
            return None
        return self.get_schadebeheerder_by_uuid(asset_uuid=asset.uuid)

    def get_schadebeheerder_by_uuid(self, asset_uuid: str) -> SchadebeheerderKenmerk | None:
        url = f"core/api/assets/{asset_uuid}/kenmerken/{self.SCHADEBEHEERDER_UUID}"
        resp = self.requester.get(url=url)
        if resp.status_code != HTTP_OK:
            logger.error(resp)
            raise ProcessLookupError(resp.content.decode())
        data = resp.json()
        if sb := data.get("schadeBeheerder"):
            return SchadebeheerderKenmerk.from_dict(sb)
        return None

    def get_schadebeheerder_by_name(self, name: str) -> list[SchadebeheerderKenmerk]:
        query_dto = QueryDTO(
            size=10,
            from_=0,
            pagingMode=PagingModeEnum.OFFSET,
            selection=SelectionDTO(
                expressions=[ExpressionDTO(terms=[TermDTO(property="naam", operator=OperatorEnum.EQ, value=f"{name}")])]
            ),
        )
        response = self.requester.post(url="core/api/beheerders/search", data=query_dto.json())
        if response.status_code != HTTP_OK:
            raise ProcessLookupError(response.content.decode("utf-8"))

        return [SchadebeheerderKenmerk.from_dict(item) for item in response.json()["data"]]

    def add_schadebeheerder_by_uuid(self, asset_uuid: str, schadebeheerder: SchadebeheerderKenmerk) -> None:
        """
        Toevoegen van een schadebeheerder aan een asset.
        :param asset_uuid: Asset UUID
        :type asset_uuid: str
        :param schadebeheerder
        :type schadebeheerder: SchadebeheerderKenmerk
        :return: None
        """
        payload = {"schadeBeheerder": {"uuid": schadebeheerder.uuid}}
        KenmerkService(self.requester).update_kenmerk_by_uuid(
            asset_uuid=asset_uuid, kenmerk_uuid=self.SCHADEBEHEERDER_UUID, request_body=payload
        )

    def add_schadebeheerder(self, asset: AssetDTO, schadebeheerder: SchadebeheerderKenmerk) -> None:
        """
        Toevoegen van een schadebeheerder aan een asset.
        :param asset: Asset
        :type asset: AssetDTO
        :param schadebeheerder
        :type schadebeheerder: SchadebeheerderKenmerk
        :return: None
        """
        return self.add_schadebeheerder_by_uuid(asset_uuid=asset.uuid, schadebeheerder=schadebeheerder)
