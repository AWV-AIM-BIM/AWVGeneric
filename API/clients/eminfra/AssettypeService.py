from collections.abc import Generator
from API.clients.eminfra.EMInfraDomain import (
    AssettypeDTO,
    QueryDTO,
    PagingModeEnum,
    SelectionDTO,
    TermDTO,
    ExpressionDTO,
    OperatorEnum,
)


MSG_ASSETTYPE_URI = 'Exactly one Assettype should be returned when searching for uri: "%s" Check URI.'


class AssettypeService:
    def __init__(self, requester):
        self.requester = requester

    def get_assettype(self, assettype_uuid: str) -> AssettypeDTO:
        """
        Get assettype by uuid

        :param assettype_uuid:
        :type assettype_uuid: str
        :return:
        :rtype:
        """
        url = f"core/api/assettypes/{assettype_uuid}"
        json_dict = self.requester.get(url).json()
        return AssettypeDTO.from_dict(json_dict)

    def search_assettype(self, uri: str) -> AssettypeDTO:
        """
        Search assettype by URI.
        One single Assettype is returned, based on an exact search of the URI.
        :param uri: assettype URI
        :type uri: str
        :return:
        """
        query_dto = QueryDTO(
            size=1,
            from_=0,
            pagingMode=PagingModeEnum.OFFSET,
            selection=SelectionDTO(
                expressions=[ExpressionDTO(terms=[TermDTO(property="uri", operator=OperatorEnum.EQ, value=uri)])]
            ),
        )
        url = "core/api/assettypes/search"
        json_dict = self.requester.post(url, data=query_dto.json()).json()
        assettypes = [AssettypeDTO.from_dict(item) for item in json_dict["data"]]
        if len(assettypes) != 1:
            raise ValueError(MSG_ASSETTYPE_URI % uri)
        return assettypes[0]

    def get_all_assettypes_generator(self, size: int = 100) -> Generator[AssettypeDTO]:
        from API.clients.eminfra.paging import offset_page_generator_get

        for _, data_list in offset_page_generator_get(
            self.requester,
            "core",
            "assettypes",
            size,
            None,
            AssettypeDTO,
            include_paging_mode=False,
        ):
            yield from data_list

    def get_all_assettypes(self, size: int = 100) -> list[AssettypeDTO]:
        return list(self.get_all_assettypes_generator(size=size))

    def get_all_legacy_assettypes_generator(self, size: int = 100) -> Generator[AssettypeDTO]:
        yield from [
            assettype_dto
            for assettype_dto in self.get_all_assettypes_generator(size)
            if assettype_dto.korteUri.startswith("lgc:")
        ]

    def get_all_otl_assettypes_generator(self, size: int = 100) -> Generator[AssettypeDTO]:
        yield from [
            assettype_dto
            for assettype_dto in self.get_all_assettypes_generator(size)
            if ":" not in assettype_dto.korteUri
        ]
