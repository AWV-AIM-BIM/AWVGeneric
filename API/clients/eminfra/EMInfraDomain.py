import dataclasses
import json
from dataclasses import dataclass, asdict as dataclass_asdict
from enum import Enum
from json import dumps
from typing import Optional, TypeVar, Any

T = TypeVar("T", bound="BaseDataclass")


def _custom_dict_factory(items: list[tuple[str, Any]]) -> dict[str, Any]:
    """Custom dict factory that respects __dict_factory_override__ on dataclass instances."""
    # First, build a temporary dict to check for override
    temp_dict = dict(items)
    # We can't easily check for override here since we don't have the original object
    # The override pattern needs to be handled at the asdict() call level
    return temp_dict


def asdict(obj: Any, *, dict_factory: type[dict] = dict) -> dict[str, Any]:
    """Wrapper around dataclasses.asdict that supports __dict_factory_override__."""
    # Check if the object has a custom dict factory override
    if hasattr(obj, "__dict_factory_override__") and callable(obj.__dict_factory_override__):
        # Use the object's custom factory
        return obj.__dict_factory_override__()
    # Otherwise use standard asdict
    return dataclass_asdict(obj, dict_factory=dict_factory)


class OperatorEnum(Enum):
    EQ = "EQ"
    CONTAINS = "CONTAINS"
    GT = "GT"
    GTE = "GTE"
    LT = "LT"
    LTE = "LTE"
    IN = "IN"
    STARTS_WITH = "STARTS_WITH"
    INTERSECTS = "INTERSECTS"


class LogicalOpEnum(Enum):
    AND = "AND"
    OR = "OR"


class GeometryNiveau(Enum):
    MIN_1 = "MIN_1"
    NUL = "NUL"
    PLUS_1 = "PLUS_1"


class GeometryBron(Enum):
    MANUEEL = "MANUEEL"
    MEETTOESTEL = "MEETTOESTEL"
    OVERERVING = "OVERERVING"


class GeometryNauwkeurigheid(Enum):
    _5 = "_5"
    _10 = "_10"
    _20 = "_20"
    _30 = "_30"
    _50 = "_50"
    _100 = "_100"
    _200 = "_200"


class KenmerkTypeEnum(Enum):
    HEEFTBIJLAGEBRON = "HeeftBijlageBron"
    HEEFTTOEGANGSPROCEDUREBRON = "HeeftToegangsprocedureBron"
    HEEFTAANVULLENDEGEOMETRIEBRON = "HeeftAanvullendeGeometrieBron"
    HEEFTBIJHORENDEASSETS = "HeeftBijhorendeAssets"
    GEOMETRIE = "Geometrie"
    AGENTS = "Agents"
    SLUITAANOPDOEL = "SluitAanOpDoel"
    SLUITAANOPBRON = "SluitAanOpBron"
    LIGTOPDOEL = "LigtOpDoel"
    LIGTOPBRON = "LigtOpBron"
    EIGENSCHAPPEN = "Eigenschappen"
    HOORTBIJ = "HoortBij"
    BESTEK = "Bestek"
    LOCATIE = "Locatie"
    BEVESTIGD_AAN = "Bevestigd aan"
    GEEFT_BEVESTIGING_AAN = "Geeft bevestiging aan"
    GEVOED_DOOR = "Gevoed door"
    GEEFT_VOEDING_AAN = "Geeft voeding aan"
    AANGESTUURD_DOOR = "Aangestuurd door"
    GEEFT_STURING_AAN = "Geeft sturing aan"
    ELEKTRISCH_AANSLUITPUNT = "Elektrisch aansluitpunt"
    VTC = "VTC"
    VPLAN = "Vplan"


RESERVED_WORD_LIST = ("from_", "_next")


class RelatieEnum(Enum):
    """
    An enumeration of relatie types with their corresponding values.
    """

    BEVESTIGING = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Bevestiging"
    BEZOEKT = "https://bz.data.wegenenverkeer.be/ns/onderdeel#Bezoekt"
    GEEFTBEVESTIGINGAAN = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#GeeftBevestigingAan"
    GEMIGREERDNAAR = "https://lgc.data.wegenenverkeer.be/ns/onderdeel#GemigreerdNaar"
    HEEFTAANVULLENDEGEOMETRIE = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftAanvullendeGeometrie"
    HEEFTBEHEER = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftBeheer"
    HEEFTBEHEERACTIE = "https://bz.data.wegenenverkeer.be/ns/onderdeel#HeeftBeheeractie"
    HEEFTBIJHORENDEASSETS = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftBijhorendeAssets"
    HEEFTBIJLAGE = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftBijlage"
    HEEFTNETWERKTOEGANG = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftNetwerktoegang"
    HEEFTNETWERKPROTECTIE = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftNetwerkProtectie"
    HEEFTTOEGANGSPROCEDURE = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HeeftToegangsprocedure"
    HOORTBIJ = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#HoortBij"
    ISADMONDERDEELVAN = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#IsAdmOnderdeelVan"
    ISNETWERKECC = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#IsNetwerkECC"
    ISSWGEHOSTOP = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#IsSWGehostOp"
    ISSWONDERDEELVAN = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#IsSWOnderdeelVan"
    LIGTOP = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#LigtOp"
    OMHULT = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Omhult"
    SLUITAANOP = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#SluitAanOp"
    STURING = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Sturing"
    VOEDT = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#Voedt"
    VOEDTAANGESTUURD = "https://wegenenverkeer.data.vlaanderen.be/ns/onderdeel#VoedtAangestuurd"


@dataclass
class BaseDataclass:
    def __dict_factory_override__(self):
        normal_dict = {k: getattr(self, k) for k in self.__dataclass_fields__}
        d = {}
        for k, v in normal_dict.items():
            if k in RESERVED_WORD_LIST:
                k = k[:-1]

            d[k] = v.value if isinstance(v, Enum) else v
        return d

    def asdict(self):
        return self._asdict_recursive()

    def _asdict_recursive(self) -> dict:
        """Recursively convert to dict, handling enums, reserved words, and nested dataclasses."""
        result = {}
        for k, v in self.__dict_factory_override__().items():
            if dataclasses.is_dataclass(v):
                result[k] = v._asdict_recursive()
            elif isinstance(v, list):
                result[k] = [
                    item._asdict_recursive() if dataclasses.is_dataclass(item) else item
                    for item in v
                ]
            else:
                result[k] = v
        return result

    def json(self):
        """
        get the json formatted string
        """
        d = self.asdict()
        return dumps(self.asdict())

    @classmethod
    def from_dict(cls, dict_: dict):
        for k in list(dict_.keys()):
            # Check for reserved words (dict keys have underscore stripped)
            for reserved in RESERVED_WORD_LIST:
                if k == reserved[:-1]:  # e.g., "from" matches "from_"
                    dict_[reserved] = dict_[k]
                    del dict_[k]
                    break
        return cls(**dict_)

    def _fix_enums(self, list_of_fields: set[tuple[str, type]]):
        for field_tuple in list_of_fields:
            attr = getattr(self, field_tuple[0])
            if attr is not None:
                setattr(self, field_tuple[0], field_tuple[1](attr))

    def _fix_nested_classes(self, list_of_fields: set[tuple[str, type[T]]]):
        for field_tuple in list_of_fields:
            attr = getattr(self, field_tuple[0])
            if attr is not None and isinstance(attr, dict):
                setattr(self, field_tuple[0], field_tuple[1].from_dict(attr))

    def _fix_nested_list_classes(self, list_of_fields: set[tuple[str, type[T]]]):
        for field_tuple in list_of_fields:
            attr = getattr(self, field_tuple[0])
            if attr is not None and isinstance(attr, list) and len(attr) > 0 and isinstance(attr[0], dict):
                setattr(self, field_tuple[0], [field_tuple[1].from_dict(a) for a in attr])

    def __str__(self):
        return json.dumps(self.asdict(), indent=4, sort_keys=True)

    # needs enum fix
    # needs to call from_dict for nested classes

    # def __post_init__(self):
    #     f = dataclasses.fields(self)
    #     for field in f:
    #         for t in get_args(field.type):
    #             if issubclass(t, BaseDataclass):
    #                 print(field.name)
    #                 attribute_value = getattr(self, field.name)
    #                 if attribute_value is not None and isinstance(attribute_value, dict):
    #                     new_value = t(**attribute_value)
    #                     setattr(self, field.name, t(**attribute_value))
    #                 pass
    #             #setattr(self, field.name, o(**getattr(self, field.name)))
    #         if get_origin(field.type) is UnionType:
    #             print('UnionType')
    #
    #         if field.name in self.reserved_word_list:
    #             setattr(self, field.name[:-1], getattr(self, field.name))
    #             delattr(self, field.name)


@dataclass
class Link(BaseDataclass):
    rel: str
    href: str


@dataclass
class ResourceRefDTO(BaseDataclass):
    uuid: str
    links: Optional[list[Link]] = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class DTOList(BaseDataclass):
    links: list[Link]
    _from: int
    totalCount: int
    size: int
    _next: str
    previous: str
    data: list


@dataclass
class AssettypeDTO(BaseDataclass):
    _type: str
    links: list[Link]
    uuid: str
    createdOn: str
    modifiedOn: str
    uri: str
    korteUri: str
    naam: str
    actief: bool
    definitie: str
    afkorting: str | None = None
    label: str | None = None
    data: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class AssettypeDTOList(DTOList):
    data: list[AssettypeDTO]

    def __post_init__(self):
        self._fix_nested_list_classes({("data", AssettypeDTO)})


@dataclass
class TermDTO(BaseDataclass):
    property: str
    value: object
    operator: OperatorEnum
    logicalOp: LogicalOpEnum | None = None
    negate: bool | None = False


@dataclass
class ExpressionDTO(BaseDataclass):
    terms: list[dict] | list[TermDTO]
    logicalOp: LogicalOpEnum | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("terms", TermDTO)})


@dataclass
class SelectionDTO(BaseDataclass):
    expressions: list[dict] | list[ExpressionDTO]
    settings: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("expressions", ExpressionDTO)})


@dataclass
class ExpansionsDTO(BaseDataclass):
    fields: list[str]


class PagingModeEnum(Enum):
    OFFSET = "OFFSET"
    CURSOR = "CURSOR"


class DirectionEnum(Enum):
    ASC = "ASC"
    DESC = "DESC"


class ApplicationEnum(Enum):
    EM_INFRA = "eminfra"
    ELISA_INFRA = "elisainfra"


class BestekKoppelingStatusEnum(Enum):
    ACTIEF = "ACTIEF"
    INACTIEF = "INACTIEF"
    TOEKOMSTIG = "TOEKOMSTIG"


class BoomstructuurAssetTypeEnum(Enum):
    ASSET = "asset"
    BEHEEROBJECT = "beheerobject"


@dataclass
class QueryDTO(BaseDataclass):
    size: int
    from_: int
    selection: dict | SelectionDTO | None = None
    fromCursor: str | None = None
    orderByProperty: str | None = None
    settings: dict | None = None
    expansions: dict | ExpansionsDTO | None = None
    orderByDirection: DirectionEnum | None = None
    pagingMode: PagingModeEnum | None = None

    def __post_init__(self):
        if self.settings is None:
            self.settings = {}
        self._fix_enums({("pagingMode", PagingModeEnum)})
        self._fix_nested_classes({("selection", SelectionDTO), ("expansions", ExpansionsDTO)})


@dataclass
class BestekRef(BaseDataclass):
    uuid: str
    type: str
    actief: bool
    links: list[Link]
    createdOn: str | None = None
    modifiedOn: str | None = None
    awvId: str | None = None
    eDeltaDossiernummer: str | None = None
    eDeltaBesteknummer: str | None = None
    aannemerNaam: str | None = None
    aannemerReferentie: str | None = None
    nummer: str | None = None
    lot: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


class BestekCategorieEnum(Enum):
    WERKBESTEK = "WERKBESTEK"
    AANLEVERBESTEK = "AANLEVERBESTEK"


class SubCategorieEnum(Enum):
    ONDERHOUD = "ONDERHOUD"
    INVESTERING = "INVESTERING"
    ONDERHOUD_EN_INVESTERING = "ONDERHOUD_EN_INVESTERING"


@dataclass
class BestekKoppeling(BaseDataclass):
    bestekRef: dict | BestekRef
    status: BestekKoppelingStatusEnum | None = None
    startDatum: str | None = None
    eindDatum: str | None = None
    categorie: BestekCategorieEnum | None = None
    subcategorie: SubCategorieEnum | None = None
    bron: str | None = None

    def __post_init__(self):
        self._fix_enums(
            {
                ("categorie", BestekCategorieEnum),
                ("subcategorie", SubCategorieEnum),
                ("status", BestekKoppelingStatusEnum),
            }
        )
        self._fix_nested_classes({("bestekRef", BestekRef)})


@dataclass
class EventType(BaseDataclass):
    description: str
    name: str


@dataclass
class EventContext(BaseDataclass):
    uuid: str
    omschrijving: str
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_classes({("links", Link)})


@dataclass
class Event(BaseDataclass):
    type: dict | EventType
    eventNumber: int
    createdOn: str
    determinedOn: str
    data: dict
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_classes({("type", EventType), ("links", Link)})


@dataclass
class LocatieKenmerk(BaseDataclass):
    _type: str
    type: dict
    links: list[Link]
    locatie: dict | None = None
    geometrie: str | None = None
    omschrijving: str | None = None
    relatie: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class ElektrischAansluitpuntKenmerk(BaseDataclass):
    _type: str
    type: dict
    links: list[Link]
    elektriciteitsAansluitingRef: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class GeometryLog(BaseDataclass):
    bron: GeometryBron
    links: list[Link]
    niveau: GeometryNiveau
    uuid: str
    wkt: str
    nauwkeurigheid: GeometryNauwkeurigheid | None = None
    overervingen: list[dict] | None = None
    gaVersie: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class GeometrieKenmerk(BaseDataclass):
    _type: str
    type: dict
    links: list[Link]
    logs: list[GeometryLog] | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link), ("logs", GeometryLog)})


@dataclass
class ToezichterKenmerk(BaseDataclass):
    _type: str
    type: dict
    links: list[Link]
    toezichter: ResourceRefDTO | None = None
    toezichtGroep: ResourceRefDTO | None = None

    def __post_init__(self):
        self._fix_nested_classes({("toezichter", ResourceRefDTO), ("toezichtGroep", ResourceRefDTO)})
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class ToezichtKenmerkUpdateDTO(BaseDataclass):
    toezichter: ResourceRefDTO | None
    toezichtGroep: ResourceRefDTO | None

    def __post_init__(self):
        self._fix_nested_classes({("toezichter", ResourceRefDTO), ("toezichtGroep", ResourceRefDTO)})


@dataclass
class SchadebeheerderKenmerk(BaseDataclass):
    _type: str
    uuid: str
    createdOn: str
    modifiedOn: str
    naam: str
    referentie: str
    actiefInterval: dict
    contactFiche: dict
    afdeling: dict | None = None
    districtDiensten: dict | None = None
    code: str | None = None
    aanspreking: str | None = None
    links: list[Link] | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class IdentiteitKenmerk(BaseDataclass):
    _type: str
    uuid: str
    actief: bool
    systeem: bool
    naam: str
    gebruikersnaam: str
    voornaam: str
    account: dict
    contactFiche: dict
    voId: str | None = None
    bron: str | None = None
    gebruikersrechtOrganisaties: list[str] | None = None
    ldapId: str | None = None
    functie: str | None = None
    links: list[Link] | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class Generator(BaseDataclass):
    uri: str
    version: str
    text: str | None = None


@dataclass
class EntryObjectContent(BaseDataclass):
    value: dict
    _type: str | None = None
    type: str | None = None


@dataclass
class EntryObject(BaseDataclass):
    id: str
    updated: str
    content: EntryObjectContent | dict
    _type: str
    links: list[Link] | None = None

    def __post_init__(self):
        self._fix_nested_classes({("content", EntryObjectContent)})
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class FeedPage(BaseDataclass):
    id: str
    base: str
    title: str
    updated: str
    generator: Generator
    links: list[Link] | None = None
    entries: list[EntryObject] | None = None

    def __post_init__(self):
        self._fix_nested_classes({("generator", Generator)})
        self._fix_nested_list_classes({("links", Link), ("entries", EntryObject)})


class AssetDTOToestand(Enum):
    IN_ONTWERP = "IN_ONTWERP"
    GEPLAND = "GEPLAND"
    GEANNULEERD = "GEANNULEERD"
    IN_OPBOUW = "IN_OPBOUW"
    IN_GEBRUIK = "IN_GEBRUIK"
    VERWIJDERD = "VERWIJDERD"
    OVERGEDRAGEN = "OVERGEDRAGEN"
    UIT_GEBRUIK = "UIT_GEBRUIK"


class ObjectType(Enum):
    INSTALLATIE = "INSTALLATIE"
    ONDERDEEL = "ONDERDEEL"
    BEHEEROBJECT = "BEHEEROBJECT"
    EIGENSCHAP = "EIGENSCHAP"
    KENMERKTYPE = "KENMERKTYPE"


@dataclass
class InfraObjectDTO(BaseDataclass):
    _type: str
    uuid: str
    createdOn: str
    modifiedOn: str
    naam: str
    actief: bool
    links: list[Link]
    kenmerken: list[dict] | None = None
    toestand: str | None = None
    authorizationMetadata: str | None = None
    parent: list[dict] | None = None
    commentaar: str | None = None
    type: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class AssetDTO(BaseDataclass):
    links: list[Link]
    _type: str
    uuid: str
    createdOn: str
    modifiedOn: str
    actief: bool
    toestand: AssetDTOToestand | None = None
    parent: InfraObjectDTO | None = None
    naam: str | None = None
    commentaar: str | None = None
    type: AssettypeDTO | None = None
    kenmerken: list[dict] | None = None  # TODO
    authorizationMetadata: list[dict] | None = None  # TODO
    children: list[dict] | None = None

    def __post_init__(self):
        self._fix_nested_classes({("type", AssettypeDTO)})
        self._fix_nested_classes({("parent", InfraObjectDTO)})
        self._fix_enums({("toestand", AssetDTOToestand)})
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class BeheerobjectDTO(BaseDataclass):
    _type: str
    uuid: str
    createdOn: str
    modifiedOn: str
    actief: bool
    links: list[Link]
    naam: str | None = None
    type: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class BeheerobjectTypeDTO(BaseDataclass):
    uuid: str
    createdOn: str
    modifiedOn: str
    naam: str
    afkorting: str
    actief: bool
    definitie: str
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


class DocumentCategorieEnum(Enum):
    AANGEBODEN_SERVICES = "AANGEBODEN_SERVICES"
    ANDER = "ANDER"
    ASBUILT_DOSSIER = "ASBUILT_DOSSIER"
    BEREKENINGSNOTA = "BEREKENINGSNOTA"
    BRIEF = "BRIEF"
    CONFIGBESTAND = "CONFIGBESTAND"
    CONSTRUCTIE_EN_MONTAGEPLAN = "CONSTRUCTIE_EN_MONTAGEPLAN"
    CONTROLEMETING_EBS = "CONTROLEMETING_EBS"
    DIMCONFIGURATIE = "DIMCONFIGURATIE"
    ELEKTRISCH_SCHEMA = "ELEKTRISCH_SCHEMA"
    FACTUUR = "FACTUUR"
    FOTO = "FOTO"
    HANDLEIDING = "HANDLEIDING"
    INTERVENTIEVERSLAG = "INTERVENTIEVERSLAG"
    KABELAANSLUITSCHEMA = "KABELAANSLUITSCHEMA"
    KEURINGSVERSLAG = "KEURINGSVERSLAG"
    LICHTSTUDIE = "LICHTSTUDIE"
    LUSSENMEETRAPPORT = "LUSSENMEETRAPPORT"
    MEETRAPPORT = "MEETRAPPORT"
    M_PLAN = "M_PLAN"
    OFFERTE = "OFFERTE"
    OPROEPDOCUMENT = "OPROEPDOCUMENT"
    PV_INGEBREKESTELLING = "PV_INGEBREKESTELLING"
    PV_OPLEVERING = "PV_OPLEVERING"
    PV_SCHADEVERWEKKER = "PV_SCHADEVERWEKKER"
    RISICOANALYSE = "RISICOANALYSE"
    SOFTWARE_DEPENDENCIES = "SOFTWARE_DEPENDENCIES"
    TECHNISCHE_FICHE = "TECHNISCHE_FICHE"
    TRACO_ATTEST = "TRACO_ATTEST"
    V_PLAN = "V_PLAN"


class ProvincieEnum(Enum):
    ANTWERPEN = "antwerpen"
    WEST_VLAANDEREN = "west-vlaanderen"
    OOST_VLAANDEREN = "oost-vlaanderen"
    VLAAMS_BRABANT = "vlaams-brabant"
    LIMBURG = "limburg"
    BRUSSEL = "brussel"


class ToezichtgroepTypeEnum(Enum):
    INTERN = "INTERN"
    EXTERN = "EXTERN"


@dataclass
class ResourceRefDTO(BaseDataclass):
    uuid: str
    links: Optional[list[Link]] = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class AssetDocumentDTO(BaseDataclass):
    uuid: str
    categorie: DocumentCategorieEnum
    naam: str
    document: list[ResourceRefDTO]
    links: list[Link]
    omschrijving: str | None = None

    def __hash__(self):
        # Hash based on name and value
        return hash(self.uuid)

    def __post_init__(self):
        self._fix_enums({("categorie", DocumentCategorieEnum)})
        self._fix_nested_list_classes({("links", Link)})
        self._fix_nested_list_classes({("document", ResourceRefDTO)})


@dataclass
class DocumentDTO(BaseDataclass):
    uuid: str
    createdOn: str
    naam: str
    mimeType: str
    storageId: str
    grootte: str
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class RelatieTypeDTO(BaseDataclass):
    _type: str
    uuid: str
    createdOn: str
    modifiedOn: str
    actief: bool
    type: dict
    toestand: AssetDTOToestand
    links: list[Link]
    naam: str | None = None
    authorizationMetadata: dict | None = None
    commentaar: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class RelatieTypeDTOList(BaseDataclass):
    relatieType: RelatieTypeDTO | dict
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})
        self._fix_nested_classes({("relatieType", RelatieTypeDTO)})


@dataclass
class PostitDTO(BaseDataclass):
    bron: str
    uuid: str
    createdOn: str
    modifiedOn: str
    links: list[Link]
    startDatum: str
    eindDatum: str  # mandatory
    commentaar: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class AgentDTO(BaseDataclass):
    uuid: str
    createdOn: str
    modifiedOn: str
    naam: str
    actief: bool
    links: list[Link]
    contactInfo: list[dict] | None = None
    voId: str | None = None
    ovoCode: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class BetrokkenerelatieDTO(BaseDataclass):
    uuid: str
    createdOn: str
    modifiedOn: str
    bron: AssetDTO
    doel: AgentDTO
    rol: str  # TODO enum
    links: list[Link]
    geldigheid: dict | None = None

    def __post_init__(self):
        self._fix_nested_classes({("bron", AssetDTO), ("doel", AgentDTO)})
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class KenmerkTypeDTO(BaseDataclass):
    uuid: str
    createdOn: str
    modifiedOn: str
    naam: str
    actief: bool
    predefined: bool
    standard: bool
    definitie: str
    links: list[Link]

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class KenmerkType(BaseDataclass):
    _type: str
    type: KenmerkTypeDTO
    links: list[Link]
    types: dict | None = None
    bestekRef: dict | None = None
    bestekKoppelingen: dict | None = None
    toezichter: dict | None = None
    toezichtGroep: dict | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class ToezichtgroepDTO(BaseDataclass):
    _type: str
    naam: str
    uuid: str
    referentie: str
    actiefInterval: str
    contactFiche: dict
    links: list[Link]
    omschrijving: str | None = None
    createdOn: str | None = None
    modifiedOn: str | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class Eigenschap(BaseDataclass):
    uuid: str
    createdOn: str
    modifiedOn: str
    uri: str
    label: str
    naam: str
    alleenLezen: bool
    actief: bool
    definitie: str
    categorie: str
    type: dict
    links: list[Link]
    kardinaliteitMin: int | None = None
    kardinaliteitMax: int | None = None

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class EigenschapValueDTO(BaseDataclass):
    typedValue: dict
    determinedOn: str
    determinedBy: str
    eigenschap: Eigenschap
    actief: bool
    kenmerkType: KenmerkTypeDTO
    alias: str | None = None

    def __post_init__(self):
        self._fix_nested_classes({("eigenschap", Eigenschap), ("kenmerkType", KenmerkTypeDTO)})


@dataclass
class EigenschapValueUpdateDTO(BaseDataclass):
    typedValue: dict
    eigenschap: Eigenschap

    def __post_init__(self):
        self._fix_nested_classes({("eigenschap", Eigenschap)})


@dataclass
class AssetTypeKenmerkTypeAddDTO(BaseDataclass):
    kenmerkType: ResourceRefDTO

    def __post_init__(self):
        self._fix_nested_classes({("kenmerkType", KenmerkTypeDTO)})


@dataclass
class AssetTypeKenmerkTypeDTO(BaseDataclass):
    kenmerkType: KenmerkTypeDTO
    actief: bool
    standard: bool

    def __post_init__(self):
        self._fix_nested_classes({("kenmerkType", KenmerkTypeDTO)})


def construct_naampad(asset: AssetDTO) -> str:
    naampad = asset.naam or ""
    parent = asset.parent
    while parent is not None:
        # parent is dictionary (Beheerobject)
        if isinstance(parent, dict):
            naampad = f"{parent.get('naam') or ''}/{naampad}"
            nxt = parent.get("parent")
            parent = nxt if isinstance(nxt, (dict, InfraObjectDTO)) else None
        elif isinstance(parent, InfraObjectDTO):
            naampad = f"{parent.naam or ''}/{naampad}"
            parent = parent.parent
        else:
            break
    return naampad


@dataclass
class AssetRelatieDTO(BaseDataclass):
    # _type: str
    links: list[Link]
    uuid: str
    createdOn: str
    modifiedOn: str
    bronAsset: AssetDTO
    doelAsset: AssetDTO
    relatieType: RelatieTypeDTO

    def __post_init__(self):
        self._fix_nested_list_classes({("links", Link)})


@dataclass
class GraphLinks(BaseDataclass):
    bronUuid: str
    doelUuid: str
    relatieTypeUuid: str
    relatieUuid: str


@dataclass
class Graph(BaseDataclass):
    nodes: list[AssetDTO]
    links: list[GraphLinks]
    limitExceeded: bool

    def __post_init__(self):
        self._fix_nested_list_classes({("nodes", AssetDTO), ("links", GraphLinks)})
