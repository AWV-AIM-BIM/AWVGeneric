from collections.abc import Generator
from API.clients.eminfra.EMInfraDomain import (
    BeheerobjectDTO,
    BeheerobjectTypeDTO,
    OperatorEnum,
    PagingModeEnum,
    QueryDTO,
    SelectionDTO,
    ExpressionDTO,
    TermDTO,
    LogicalOpEnum,
    AssetDTO,
    BoomstructuurAssetTypeEnum,
)
from API.constants.http import HTTP_ACCEPTED


MSG_DEFAULT_BEHEEROBJECT_NOT_FOUND = "Default beheerobjecttype 'INSTAL (Beheerobject)' not found"

MSG_REMOVE_PARENT_FAILED = "Failed to remove parent from asset: %s"


class BeheerobjectService:
    def __init__(self, requester):
        self.requester = requester

    def get_beheerobject(self, beheerobject_uuid: str) -> BeheerobjectDTO:
        url = f"core/api/beheerobjecten/{beheerobject_uuid}"
        json_dict = self.requester.get(url).json()
        return BeheerobjectDTO.from_dict(json_dict)

    def search_beheerobjecten_generator(
        self,
        naam: str,
        beheerobjecttype: BeheerobjectTypeDTO | None = None,
        actief: bool | None = None,
        operator: OperatorEnum = OperatorEnum.CONTAINS,
    ) -> Generator[BeheerobjectDTO]:
        expressions: list[ExpressionDTO] = [
            ExpressionDTO(terms=[TermDTO(property="naam", operator=operator, value=naam)])
        ]
        if beheerobjecttype:
            expressions.append(
                ExpressionDTO(
                    logicalOp=LogicalOpEnum.AND,
                    terms=[TermDTO(property="type", operator=OperatorEnum.EQ, value=beheerobjecttype.uuid)],
                )
            )
        if actief is not None:
            expressions.append(
                ExpressionDTO(
                    logicalOp=LogicalOpEnum.AND,
                    terms=[TermDTO(property="actief", operator=OperatorEnum.EQ, value=actief)],
                )
            )

        query_dto = QueryDTO(
            size=100,
            from_=0,
            pagingMode=PagingModeEnum.OFFSET,
            selection=SelectionDTO(expressions=expressions),
        )

        url = "core/api/beheerobjecten/search"
        while True:
            json_dict = self.requester.post(url, data=query_dto.json()).json()
            yield from [BeheerobjectDTO.from_dict(item) for item in json_dict["data"]]
            dto_list_total = json_dict["totalCount"]
            query_dto.from_ = json_dict["from"] + query_dto.size
            if query_dto.from_ >= dto_list_total:
                break

    def get_beheerobjecttypes(self) -> list[BeheerobjectTypeDTO]:
        url = "core/api/beheerobjecttypes"
        json_dict = self.requester.get(url).json()
        return [BeheerobjectTypeDTO.from_dict(item) for item in json_dict["data"]]

    def create_beheerobject(self, naam: str, beheerobjecttype: BeheerobjectTypeDTO | None = None) -> dict | None:
        """

        :param naam:
        :param beheerobjecttype: Optional parameter. Set default value to installatie when missing
        :return:
        """
        if beheerobjecttype is None:
            beheerobjecttypes = self.get_beheerobjecttypes()
            default_beheerobjecttype = [item for item in beheerobjecttypes if item.naam == "INSTAL (Beheerobject)"]
            if not default_beheerobjecttype:
                raise ValueError(MSG_DEFAULT_BEHEEROBJECT_NOT_FOUND)
            beheerobjecttype = default_beheerobjecttype[0]
        json_body = {"naam": naam, "typeUuid": beheerobjecttype.uuid}
        url = "core/api/beheerobjecten"
        response = self.requester.post(url, json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            raise ProcessLookupError(response.content.decode("utf-8"))
        return response.json()

    def wijzig_boomstructuur_by_uuid(
        self,
        child_asset_uuid: str,
        parent_asset_uuid: str,
        parentType: BoomstructuurAssetTypeEnum = BoomstructuurAssetTypeEnum.ASSET,
    ) -> None:
        """
        Assets verplaatsen in de boomstructuur met 1 parent en 1 child-asset.

        :param child_asset_uuid:
        :param parent_asset_uuid:
        :return:
        """
        json_body = {
            "name": "reorganize",
            "moveOperations": [
                {
                    "assetsUuids": [f"{child_asset_uuid}"],
                    "targetType": parentType.value,
                    "targetUuid": f"{parent_asset_uuid}",
                }
            ],
        }
        response = self.requester.put(url="core/api/beheerobjecten/ops/reorganize", json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            raise ProcessLookupError(response.content.decode("utf-8"))

    def wijzig_boomstructuur(
        self,
        childAsset: AssetDTO,
        parentAsset: AssetDTO,
        parentType: BoomstructuurAssetTypeEnum = BoomstructuurAssetTypeEnum.ASSET,
    ) -> None:
        """
        Assets verplaatsen in de boomstructuur met 1 parent en 1 child-asset.

        :param childAsset:
        :param parentAsset:
        :return:
        """
        return self.wijzig_boomstructuur_by_uuid(
            child_asset_uuid=childAsset.uuid, parent_asset_uuid=parentAsset.uuid, parentType=parentType
        )

    def update_beheerobject_status(self, beheerObject: BeheerobjectDTO, status: bool) -> dict:
        type_uuid = beheerObject.type.get("uuid") if isinstance(beheerObject.type, dict) else None
        json_body = {"naam": beheerObject.naam, "actief": status, "typeUuid": type_uuid}
        response = self.requester.put(url=f"core/api/beheerobjecten/{beheerObject.uuid}", json=json_body)
        if response.status_code != HTTP_ACCEPTED:
            raise ProcessLookupError(response.content.decode("utf-8"))
        return response.json()

    def remove_asset_from_parent_by_uuid(self, asset_uuid: str, parent_asset_uuid: str) -> dict:
        """
        Remove an asset from its parent.
        Wordt gebruikt om een asset uit een boomstructuur te halen, bijvoorbeeld bij OTL-assets.

        :param asset_uuid: Asset uuid to remove from a tree
        :type asset_uuid: str
        :param parent_asset_uuid: Parent asset uuid
        :type parent_asset_uuid: str
        :return: dict
        """
        payload = {
            "name": "remove",
            "description": "Verwijderen uit boomstructuur van 1 asset",
            "async": False,
            "uuids": [asset_uuid],
        }
        url = f"core/api/beheerobjecten/{parent_asset_uuid}/assets/ops/remove"
        response = self.requester.put(url=url, json=payload)
        if response.status_code != HTTP_ACCEPTED:
            raise ProcessLookupError(MSG_REMOVE_PARENT_FAILED % response.text)
        return response.json()

    def remove_asset_from_parent(self, asset: AssetDTO, parent_asset: AssetDTO) -> dict:
        """
        Remove an asset from its parent.
        Wordt gebruikt om een asset uit een boomstructuur te halen, bijvoorbeeld bij OTL-assets.

        :param asset: Asset to remove from a tree
        :type asset: AssetDTO
        :param parent_asset: Parent asset.
        :type parent_asset: AssetDTO
        :return: dict
        """
        return self.remove_asset_from_parent_by_uuid(asset_uuid=asset.uuid, parent_asset_uuid=parent_asset.uuid)
