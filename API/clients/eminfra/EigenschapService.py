import logging
from collections.abc import Generator

from API.clients.eminfra.EMInfraDomain import (
    Eigenschap,
    PagingModeEnum,
    SelectionDTO,
    ExpressionDTO,
    TermDTO,
    QueryDTO,
    OperatorEnum,
    LogicalOpEnum,
    EigenschapValueDTO,
    EigenschapValueUpdateDTO,
    KenmerkTypeEnum,
    AssetDTO,
    KenmerkType,
)
from API.clients.eminfra.KenmerkService import KenmerkService
from API.constants.http import HTTP_OK, HTTP_ACCEPTED

logger = logging.getLogger(__name__)


MSG_EIGENSCHAPPEN_NOT_FOUND = "Eigenschappen konden niet opgehaald worden."


class EigenschapService:
    def __init__(self, requester):
        self.requester = requester

    def get_all_eigenschappen_as_text_generator(self, size: int = 100) -> Generator[str]:
        from API.clients.eminfra.paging import offset_page_generator_get

        for _, data_list in offset_page_generator_get(
            self.requester,
            "core",
            "eigenschappen",
            size,
            None,
            None,
            include_paging_mode=False,
        ):
            yield from data_list

    def search_eigenschappen(self, eigenschap_naam: str, uri: str | None = None) -> list[Eigenschap]:
        """
        Search Eigenschap with "eigenschap_naam" (mandatory) and "uri" (optional) parameters.
        The optional parameter "uri" results in one single list item Eigenschap.
        This is usefull when searching for a common eigenschap like e.g. 'merk', 'hoogte',

        :param eigenschap_naam:
        :param uri:
        :return:
        """
        query_dto = QueryDTO(
            size=10,
            from_=0,
            pagingMode=PagingModeEnum.OFFSET,
            selection=SelectionDTO(
                expressions=[
                    ExpressionDTO(terms=[TermDTO(property="naam", operator=OperatorEnum.EQ, value=eigenschap_naam)])
                ]
            ),
        )

        if uri:
            expression_uri = ExpressionDTO(
                terms=[TermDTO(property="uri", operator=OperatorEnum.CONTAINS, value=uri)], logicalOp=LogicalOpEnum.AND
            )
            sel = query_dto.selection
            exprs: list[ExpressionDTO] = (
                [e for e in sel.expressions if isinstance(e, ExpressionDTO)] if isinstance(sel, SelectionDTO) else []
            )
            exprs.append(expression_uri)
            query_dto.selection = SelectionDTO(expressions=exprs)

        response = self.requester.post("core/api/eigenschappen/search", data=query_dto.json())
        if response.status_code != HTTP_OK:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))

        return [Eigenschap.from_dict(item) for item in response.json()["data"]]

    def update_eigenschap_by_uuid(
        self,
        asset_uuid: str,
        eigenschap: EigenschapValueDTO | EigenschapValueUpdateDTO,
        kenmerktype: KenmerkType | None = None,
    ) -> None:
        """
        Updates an eigenschap value on an asset, handling both DTO types.

        :param asset_uuid: Asset uuid
        :type asset_uuid: str
        :param eigenschap
        :type eigenschap: EigenschapValueDTO | EigenschapValueUpdateDTO
        :param kenmerktype
        :type kenmerktype: KenmerkType
        """
        request_body = {"data": [{"eigenschap": eigenschap.eigenschap.asdict(), "typedValue": eigenschap.typedValue}]}

        # Determine how to retrieve the UUID for the kenmerk
        if hasattr(eigenschap, "kenmerkType") and hasattr(eigenschap.kenmerkType, "uuid"):
            kenmerk_uuid = eigenschap.kenmerkType.uuid
        elif isinstance(kenmerktype, dict):
            kenmerk_uuid = kenmerktype.get("uuid")
        else:
            kenmerk_uuid = None

        response = self.requester.patch(
            url=f"core/api/assets/{asset_uuid}/kenmerken/{kenmerk_uuid}/eigenschapwaarden", json=request_body
        )
        if response.status_code != HTTP_ACCEPTED:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))

    def update_eigenschap(self, asset: AssetDTO, eigenschap: EigenschapValueDTO | EigenschapValueUpdateDTO) -> None:
        """
        Updates an eigenschap value on an asset, handling both DTO types.

        :param asset: Asset
        :type asset: AssetDTO
        :param eigenschap
        :type eigenschap: EigenschapValueDTO | EigenschapValueUpdateDTO
        """
        return self.update_eigenschap_by_uuid(asset_uuid=asset.uuid, eigenschap=eigenschap)

    def list_eigenschap(self, kenmerktype_id: str) -> list[Eigenschap]:
        url = f"core/api/kenmerktypes/{kenmerktype_id}/eigenschappen"
        json_dict = self.requester.get(url).json()
        return [Eigenschap.from_dict(item["eigenschap"]) for item in json_dict["data"]]

    def get_eigenschappen(self, asset_uuid: str, kenmerktype: KenmerkTypeEnum) -> list[EigenschapValueDTO] | None:
        """
        Haal de waarde op van een bepaalde eigenschap.
        """
        # ophalen kenmerk_uuid
        kenmerk_service = KenmerkService(requester=self.requester)
        kenmerken = kenmerk_service.get_kenmerken_by_uuid(asset_uuid=asset_uuid, naam=kenmerktype)
        if not kenmerken:
            return None
        kenmerk = kenmerken[0]

        kenmerk_uuid = kenmerk.type.uuid if kenmerk.type is not None else None
        # ophalen alle eigenschapwaarden
        url = f"core/api/assets/{asset_uuid}/kenmerken/{kenmerk_uuid}/eigenschapwaarden"
        json_dict = self.requester.get(url).json()
        eigenschap = [EigenschapValueDTO.from_dict(item) for item in json_dict["data"]]

        if eigenschap == []:
            return None
        elif len(eigenschap) == 1:
            return eigenschap[0]
        else:
            raise ValueError(MSG_EIGENSCHAPPEN_NOT_FOUND)

    def search_eigenschapwaarden(self, asset_uuid: str) -> list[EigenschapValueDTO]:
        url = f"core/api/assets/{asset_uuid}/kenmerken/cef6a3c0-fd1b-48c3-8ee0-f723e55dd02b/eigenschapwaarden"
        response = self.requester.post(url=url)
        if response.status_code != HTTP_OK:
            logger.error(response)
            raise ProcessLookupError(response.content.decode("utf-8"))

        return [EigenschapValueDTO.from_dict(item) for item in response.json()["data"]]

    def get_eigenschapwaarden(
        self, asset_uuid: str, kenmerk_uuid: str, eigenschap_naam: str | None = None
    ) -> list[EigenschapValueDTO]:
        url = f"core/api/assets/{asset_uuid}/kenmerken/{kenmerk_uuid}/eigenschapwaarden"
        json_dict = self.requester.get(url).json()
        eigenschap_value_list = [EigenschapValueDTO.from_dict(item) for item in json_dict["data"]]
        if eigenschap_naam:
            eigenschap_value_list = [item for item in eigenschap_value_list if item.eigenschap.naam == eigenschap_naam]
        return eigenschap_value_list
