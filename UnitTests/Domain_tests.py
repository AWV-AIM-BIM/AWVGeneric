from dataclasses import dataclass
from enum import Enum

from API.clients.eminfra.EMInfraDomain import BaseDataclass


class SampleEnum(Enum):
    VALUE1 = "value1"
    VALUE2 = "value2"


@dataclass
class SampleClass(BaseDataclass):
    prop_str: str | None = None
    prop_list_str: list[str] | None = None
    prop_int: int | None = None
    prop_bool: bool | None = None
    prop_object: object | None = None
    test_enum: SampleEnum | None = None
    from_: str | None = None

    def __post_init__(self):
        self._fix_enums({("test_enum", SampleEnum)})


@dataclass
class NestingSampleClass(BaseDataclass):
    nested: SampleClass | None = None
    nested_list: list[SampleClass] | None = None

    def __post_init__(self):
        self._fix_nested_classes({("nested", SampleClass)})
        self._fix_nested_list_classes({("nested_list", SampleClass)})


def test_non_nested_class():
    t = SampleClass(
        prop_str="test",
        prop_list_str=["test1", "test2"],
        prop_int=1,
        prop_bool=True,
        prop_object=1.0,
        test_enum=SampleEnum.VALUE1,
    )
    d = t.asdict()
    assert d == {
        "prop_str": "test",
        "prop_list_str": ["test1", "test2"],
        "prop_int": 1,
        "prop_bool": True,
        "prop_object": 1.0,
        "test_enum": "value1",
        "from": None,
    }
    assert t.json() == (
        '{"prop_str": "test", "prop_list_str": ["test1", "test2"], "prop_int": 1, "prop_bool": true, '
        '"prop_object": 1.0, "test_enum": "value1", "from": null}'
    )

    t_created = SampleClass.from_dict(d)
    assert t_created == t


def test_reserved_prop():
    t = SampleClass(from_="test")
    d = t.asdict()
    assert d == {
        "from": "test",
        "prop_str": None,
        "prop_list_str": None,
        "prop_int": None,
        "prop_bool": None,
        "prop_object": None,
        "test_enum": None,
    }


def test_nested_class():
    n = NestingSampleClass(nested=SampleClass(prop_str="test", prop_list_str=["test1", "test2"], prop_bool=True))
    d = n.asdict()
    assert d == {
        "nested": {
            "from": None,
            "prop_str": "test",
            "prop_list_str": ["test1", "test2"],
            "prop_int": None,
            "prop_bool": True,
            "prop_object": None,
            "test_enum": None,
        },
        "nested_list": None,
    }
    assert n.json() == (
        '{"nested": {"prop_str": "test", "prop_list_str": ["test1", "test2"], "prop_int": null, '
        '"prop_bool": true, "prop_object": null, "test_enum": null, "from": null}, "nested_list": null}'
    )

    n_created = NestingSampleClass.from_dict(d)
    assert n_created == n


def test_nested_class_list():
    t1 = SampleClass(prop_str="test1")
    t2 = SampleClass(prop_str="test2")
    n = NestingSampleClass(nested_list=[t1, t2])
    d = n.asdict()
    assert d == {
        "nested": None,
        "nested_list": [
            {
                "from": None,
                "prop_str": "test1",
                "prop_list_str": None,
                "prop_int": None,
                "prop_bool": None,
                "prop_object": None,
                "test_enum": None,
            },
            {
                "from": None,
                "prop_str": "test2",
                "prop_list_str": None,
                "prop_int": None,
                "prop_bool": None,
                "prop_object": None,
                "test_enum": None,
            },
        ],
    }
    assert n.json() == (
        '{"nested": null, "nested_list": [{"prop_str": "test1", "prop_list_str": null, '
        '"prop_int": null, "prop_bool": null, "prop_object": null, "test_enum": null, "from": null}, '
        '{"prop_str": "test2", "prop_list_str": null, "prop_int": null, "prop_bool": null, '
        '"prop_object": null, "test_enum": null, "from": null}]}'
    )

    n_created = NestingSampleClass.from_dict(d)
    assert n_created == n
