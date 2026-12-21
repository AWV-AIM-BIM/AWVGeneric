import dataclasses
import json
from dataclasses import dataclass, asdict as dataclass_asdict
from enum import Enum
from typing import Optional, Any, TypeVar
from collections.abc import Callable

from API.clients.davie.enums import (
    AanleveringStatus,
    AanleveringSubstatus,
    ExportType,
    LevelOfGeometry as LevelOfGeometryEnum,
    MethodEnum,
)

T = TypeVar("T", bound="BaseDataclass")

RESERVED_WORD_LIST = ("from_", "_next")


def _custom_dict_factory(items: list[tuple[str, Any]]) -> dict[str, Any]:
    """Custom dict factory that respects __dict_factory_override__ on dataclass instances."""
    temp_dict: dict[str, Any] = dict(items)
    return temp_dict


def _apply_aanleveringnummer_alias(dict_: dict[str, Any]) -> None:
    """Handle the alias aanleveringnummer -> nummer by mutating the input dict."""
    if "aanleveringnummer" in dict_ and "nummer" not in dict_:
        dict_["nummer"] = dict_.pop("aanleveringnummer")


def _apply_reserved_word_aliases(dict_: dict[str, Any]) -> None:
    """Rename reserved-word keys back to their underscored form."""
    for k in list(dict_.keys()):
        for reserved in RESERVED_WORD_LIST:
            if k == reserved[:-1]:
                dict_[reserved] = dict_[k]
                del dict_[k]
                break


def asdict(obj: Any, *, dict_factory: Callable[[list[tuple[str, Any]]], dict[str, Any]] = dict) -> dict[str, Any]:
    """Wrapper around dataclasses.asdict that supports __dict_factory_override__."""
    if hasattr(obj, "__dict_factory_override__") and callable(obj.__dict_factory_override__):
        return obj.__dict_factory_override__()
    return dataclass_asdict(obj, dict_factory=dict_factory)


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

    def _asdict_recursive(self) -> dict[str, Any]:
        """Recursively convert to dict, handling enums, reserved words, and nested dataclasses."""
        result: dict[str, Any] = {}
        for k, v in self.__dict_factory_override__().items():
            result[k] = self._convert_value(v)
        return result

    def _convert_value(self, v: Any) -> Any:
        """Convert a single value to its serializable form."""
        if dataclasses.is_dataclass(v) and not isinstance(v, type):
            return v._asdict_recursive()
        if isinstance(v, list):
            return [self._convert_list_item(item) for item in v]
        return v

    def _convert_list_item(self, item: Any) -> Any:
        """Convert a single list item to its serializable form."""
        if dataclasses.is_dataclass(item) and not isinstance(item, type):
            return item._asdict_recursive()
        return item

    def json(self):
        d = self.asdict()
        return json.dumps(self.asdict())

    @classmethod
    def from_dict(cls: type[T], dict_: dict[str, Any]) -> T:
        _apply_aanleveringnummer_alias(dict_)
        _apply_reserved_word_aliases(dict_)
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
            if self._is_nonempty_list_of_dicts(attr):
                setattr(self, field_tuple[0], [field_tuple[1].from_dict(a) for a in attr])

    def _is_nonempty_list_of_dicts(self, attr: Any) -> bool:
        return attr is not None and isinstance(attr, list) and len(attr) > 0 and isinstance(attr[0], dict)

    def __str__(self):
        return json.dumps(self.asdict(), indent=4, sort_keys=True)


@dataclass
class HateoasLink(BaseDataclass):
    href: str
    method: MethodEnum


@dataclass
class AanleveringHateoasLinks(BaseDataclass):
    asisaanvragen: Optional[HateoasLink] = None
    bijlageopladen: Optional[HateoasLink] = None
    hoofdbestandopladen: Optional[HateoasLink] = None
    doorstromingfouten: Optional[HateoasLink] = None
    doorstromingidmapping: Optional[HateoasLink] = None
    doorstromingstatistieken: Optional[HateoasLink] = None
    exportaanvraag: Optional[HateoasLink] = None
    exportaanvraagfouten: Optional[HateoasLink] = None
    finaliseren: Optional[HateoasLink] = None
    genegeerdedata: Optional[HateoasLink] = None
    self: Optional[HateoasLink] = None
    validatiefouten: Optional[HateoasLink] = None
    verificatierapport: Optional[HateoasLink] = None
    wijzigen: Optional[HateoasLink] = None
    wijzigenbestanden: Optional[HateoasLink] = None
    annuleren: Optional[HateoasLink] = None


@dataclass
class AanleveringHistoriekItem(BaseDataclass):
    tijdstip: str
    volledigeNaam: str
    omschrijving: Optional[str] = None
    status: Optional[AanleveringStatus] = None
    substatus: Optional[AanleveringSubstatus] = None
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class PagedAanleveringHistoriekResultaat(BaseDataclass):
    data: list[AanleveringHistoriekItem]
    from_: int = dataclasses.field(metadata={"alias": "from"})
    total: int = 0
    size: int = 0
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class OndernemingInfo(BaseDataclass):
    ondernemingsnummer: Optional[str] = None
    naam: Optional[str] = None


@dataclass
class AanleveringInfo(BaseDataclass):
    dossiernummer: Optional[str] = None
    besteknummer: Optional[str] = None
    bestekOmschrijving: Optional[str] = None
    dienstbevelId: Optional[str] = None
    dienstbevelOmschrijving: Optional[str] = None
    ondernemingInfo: Optional[OndernemingInfo] = None


@dataclass
class Aanlevering(BaseDataclass):
    id: str
    nummer: Optional[str] = None
    status: Optional[AanleveringStatus] = None
    substatus: Optional[AanleveringSubstatus] = None
    aanvrager: Optional[dict[str, object]] = None
    ondernemingsnummer: Optional[str] = None
    info: Optional[AanleveringInfo] = None
    vervalOfEinddatum: Optional[str] = None
    aangemaaktOp: Optional[str] = None
    aangemaaktDoor: Optional[dict[str, object]] = None
    gewijzigdOp: Optional[str] = None
    gewijzigdDoor: Optional[dict[str, object]] = None
    type: Optional[str] = None
    oorsprong: Optional[str] = None
    version: Optional[str] = None

    def __post_init__(self):
        self._fix_enums(
            {
                ("status", AanleveringStatus),
                ("substatus", AanleveringSubstatus),
            }
        )


@dataclass
class AanleveringResultaat(BaseDataclass):
    aanlevering: Aanlevering
    links: AanleveringHateoasLinks

    def __post_init__(self):
        self._fix_nested_classes({("aanlevering", Aanlevering), ("links", AanleveringHateoasLinks)})


@dataclass
class AanleveringCreatie(BaseDataclass):
    pass


@dataclass
class AanleveringCreatieMedewerker(AanleveringCreatie):
    verificatorId: str
    referentie: str = dataclasses.field(metadata={"max_length": 80})
    besteknummer: Optional[str] = None
    bestekomschrijving: Optional[str] = None
    dienstbevelnummer: Optional[str] = None
    dienstbevelomschrijving: Optional[str] = None
    dossiernummer: Optional[str] = None
    nota: Optional[str] = dataclasses.field(default=None, metadata={"max_length": 250})
    type: str = "aanmakenAanleveringMedewerker"
    niveau: Optional[str] = None


@dataclass
class AanleveringCreatieOpdrachtnemer(AanleveringCreatie):
    ondernemingsnummer: str
    besteknummer: str
    dossiernummer: str
    referentie: str = dataclasses.field(metadata={"max_length": 80})
    dienstbevelnummer: Optional[str] = None
    nota: Optional[str] = dataclasses.field(default=None, metadata={"max_length": 250})
    type: str = "aanmakenAanleveringOpdrachtnemer"


@dataclass
class AanleveringCreatieControlefiche(AanleveringCreatie):
    referentie: Optional[str] = dataclasses.field(default=None, metadata={"max_length": 80})
    ondernemingsnummer: Optional[str] = None
    besteknummer: Optional[str] = None
    dienstbevelnummer: Optional[str] = None
    dossiernummer: Optional[str] = None
    type: str = "aanmakenAanleveringControleFiche"


@dataclass
class AanleveringBestand(BaseDataclass):
    id: str
    aanleveringId: Optional[str] = None
    argusId: Optional[str] = None
    bestandsnaam: Optional[str] = None
    aangemaaktOp: Optional[str] = None
    aangemaaktDoor: Optional[dict[str, object]] = None
    grootte: Optional[str] = None
    bestandMetadata: dict[str, object] = dataclasses.field(default_factory=dict)
    version: Optional[str] = None
    artefactId: Optional[str] = None


@dataclass
class AanleveringBestandHateoasLinks(BaseDataclass):
    self: Optional[HateoasLink] = None
    downloaden: Optional[HateoasLink] = None
    verwijderen: Optional[HateoasLink] = None
    wijzigen: Optional[HateoasLink] = None


@dataclass
class AanleveringBestandResultaat(BaseDataclass):
    bestand: AanleveringBestand
    links: AanleveringBestandHateoasLinks

    def __post_init__(self):
        self._fix_nested_classes({("bestand", AanleveringBestand), ("links", AanleveringBestandHateoasLinks)})


@dataclass
class PagedAanleveringBestandResultaat(BaseDataclass):
    data: list[AanleveringBestandResultaat]
    from_: int = dataclasses.field(metadata={"alias": "from"})
    total: int = 0
    size: int = 0
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class AsIsAssetType(BaseDataclass):
    typeURI: str
    includeRelaties: Optional[bool] = None


@dataclass
class XlsxExportOptions(BaseDataclass):
    includeAfgeleideWeglocatie: Optional[bool] = None
    includePuntlocaties: Optional[bool] = None
    includeGeometrieInfo: Optional[bool] = None
    includeRelatieInfo: Optional[bool] = None


@dataclass
class AsIsAanvraagCreatie(BaseDataclass):
    geometrie: Optional[str] = None
    exportType: ExportType = ExportType.JSON
    assetTypes: list[Any] = dataclasses.field(default_factory=list)
    levelOfGeometry: LevelOfGeometryEnum = LevelOfGeometryEnum.ALLES
    emailAdres: Optional[str] = None
    xlsxExportOptions: Optional[XlsxExportOptions] = None

    def __post_init__(self):
        self._fix_enums(
            {
                ("exportType", ExportType),
                ("levelOfGeometry", LevelOfGeometryEnum),
            }
        )


@dataclass
class AsIsAanvraagHateoasLinks(BaseDataclass):
    self: Optional[HateoasLink] = None


@dataclass
class AsIsAanvraag(BaseDataclass):
    id: str
    aanleveringId: str
    exportType: Optional[ExportType] = None
    status: Optional[str] = None
    oorsprong: Optional[str] = None
    version: Optional[str] = None

    def __post_init__(self):
        self._fix_enums({("exportType", ExportType)})


@dataclass
class AsIsAanvraagResultaat(BaseDataclass):
    asisAanvraag: AsIsAanvraag
    links: dict[str, HateoasLink] = dataclasses.field(default_factory=dict)

    def __post_init__(self):
        self._fix_nested_classes({("asisAanvraag", AsIsAanvraag)})


@dataclass
class PagedAsIsAanvraagResultaat(BaseDataclass):
    data: list[AsIsAanvraagResultaat]
    from_: int = dataclasses.field(metadata={"alias": "from"})
    total: int = 0
    size: int = 0
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class LosseValidatie(BaseDataclass):
    id: str
    nummer: Optional[str] = None
    status: Optional[str] = None
    substatus: Optional[str] = None
    type: Optional[str] = None
    oorsprong: Optional[str] = None
    version: Optional[str] = None
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class LosseValidatieResultaat(BaseDataclass):
    losseValidatie: LosseValidatie
    links: dict[str, object] = dataclasses.field(default_factory=dict)

    def __post_init__(self):
        self._fix_nested_classes({("losseValidatie", LosseValidatie)})


@dataclass
class LosseValidatieBestand(BaseDataclass):
    id: str
    argusId: Optional[str] = None
    bestandsnaam: Optional[str] = None
    aangemaaktOp: Optional[str] = None
    aangemaaktDoor: Optional[dict[str, object]] = None
    grootte: Optional[str] = None
    bestandMetadata: dict[str, object] = dataclasses.field(default_factory=dict)
    version: Optional[str] = None
    artefactId: Optional[str] = None


@dataclass
class LosseValidatieBestandResultaat(BaseDataclass):
    bestand: LosseValidatieBestand
    links: dict[str, object] = dataclasses.field(default_factory=dict)

    def __post_init__(self):
        self._fix_nested_classes({("bestand", LosseValidatieBestand)})


@dataclass
class PagedLosseValidatieBestandResultaat(BaseDataclass):
    data: list[LosseValidatieBestandResultaat]
    from_: int = dataclasses.field(metadata={"alias": "from"})
    total: int = 0
    size: int = 0
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class OpgelijsteAanlevering(BaseDataclass):
    id: str
    isStudie: Optional[bool] = None
    aanleveringnummer: Optional[str] = None
    aanvrager: Optional[str] = None
    referentie: Optional[str] = None
    dossierNummer: Optional[str] = None
    besteknummer: Optional[str] = None
    dienstbevelnummer: Optional[str] = None
    aanmaakDatum: Optional[str] = None
    vervalOfEinddatum: Optional[str] = None
    status: Optional[AanleveringStatus] = None
    substatus: Optional[AanleveringSubstatus] = None
    omschrijving: Optional[str] = None
    type: Optional[str] = None

    def __post_init__(self):
        self._fix_enums(
            {
                ("status", AanleveringStatus),
                ("substatus", AanleveringSubstatus),
            }
        )


@dataclass
class OpgelijsteAanleveringResultaat(BaseDataclass):
    aanlevering: OpgelijsteAanlevering

    def __post_init__(self):
        self._fix_nested_classes({("aanlevering", OpgelijsteAanlevering)})


@dataclass
class PagedOpgelijsteAanleveringResultaat(BaseDataclass):
    data: list[OpgelijsteAanleveringResultaat]
    from_: int = dataclasses.field(metadata={"alias": "from"})
    total: int = 0
    size: int = 0
    links: dict[str, object] = dataclasses.field(default_factory=dict)


@dataclass
class ApiError(BaseDataclass):
    message: str
    detail: Optional[str] = None
