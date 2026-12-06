"""主空間物件模型（卷四 §1, §4.3）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import PurePath
from types import MappingProxyType
from typing import Any, Mapping
import copy
import uuid


class ObjectType(str, Enum):
    FILE = "file"
    DIR = "dir"
    DEVICE = "device"
    SOCKET = "socket"
    EVENT = "event"
    SURFACE = "surface"
    GPU_CONTEXT = "gpu-context"
    SHM = "shm"
    TOKEN = "token"
    SERVICE = "service"  # 內部服務物件


class Namespace(str, Enum):
    PER_JOB = "per-job"
    PER_TENANT = "per-tenant"
    GLOBAL_RO = "global-ro"
    PERSONA_PRIVATE = "persona-private"


class Intent(str, Enum):
    DURABLE = "DURABLE"
    LATENCY = "LATENCY"
    DISCARDABLE = "DISCARDABLE"
    BULK = "BULK"


@dataclass
class ObjectTraits:
    regenerable: bool = False  # 0 = 不可重建，1 = 可重建
    intent: Intent = Intent.DURABLE
    durability: int = 1  # 需要幾份副本才能宣告安全


@dataclass(frozen=True)
class ObjectTraitsView:
    regenerable: bool
    intent: Intent
    durability: int


@dataclass(frozen=True)
class ObjectView:
    """Detached immutable observation of a published Mainspace object."""
    obj_id: str
    obj_type: ObjectType
    namespace: Namespace
    name: str
    traits: ObjectTraitsView
    data: Mapping[str, Any]
    owner_id: str


def _copy_object_value(value: Any) -> Any:
    """Copy supported object payload values; reject opaque mutable aliases."""
    if value is None or isinstance(value, (bool, int, float, str, bytes, Enum, PurePath)):
        return value
    if isinstance(value, bytearray):
        return bytes(value)
    if isinstance(value, dict):
        return {_copy_object_value(k): _copy_object_value(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_copy_object_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_copy_object_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_copy_object_value(item) for item in value)
    raise TypeError(f"unsupported mutable/opaque object data value: {type(value).__name__}")


def _freeze_object_value(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({k: _freeze_object_value(v) for k, v in value.items()})
    if isinstance(value, list):
        return tuple(_freeze_object_value(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_freeze_object_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_object_value(item) for item in value)
    return value


def snapshot_object(obj: "MsObject") -> ObjectView:
    traits = obj.traits
    copied_data = _copy_object_value(obj.data)
    return ObjectView(
        obj_id=obj.obj_id, obj_type=obj.obj_type, namespace=obj.namespace,
        name=obj.name,
        traits=ObjectTraitsView(traits.regenerable, traits.intent, traits.durability),
        data=_freeze_object_value(copied_data), owner_id=obj.owner_id,
    )


@dataclass
class MsObject:
    obj_id: str
    obj_type: ObjectType
    namespace: Namespace
    name: str
    traits: ObjectTraits = field(default_factory=ObjectTraits)
    data: dict = field(default_factory=dict)  # 服務私有資料（最小版）
    _owner_id: str = ""  # private namespace ownership key

    @property
    def owner_id(self) -> str:
        """Immutable namespace owner key assigned before publication."""
        return self._owner_id

    @staticmethod
    def create(obj_type: ObjectType, namespace: Namespace, name: str,
               traits: ObjectTraits | None = None, data: dict | None = None,
               owner_id: str = "") -> "MsObject":
        if traits is not None and not isinstance(traits, ObjectTraits):
            raise TypeError("traits must be ObjectTraits or None")
        if data is not None and not isinstance(data, dict):
            raise TypeError("data must be a dict or None")
        owned_traits = copy.copy(traits) if traits is not None else ObjectTraits()
        owned_data = _copy_object_value(data) if data is not None else {}
        return MsObject(
            obj_id=str(uuid.uuid4()),
            obj_type=obj_type,
            namespace=namespace,
            name=name,
            traits=owned_traits,
            data=owned_data,
            _owner_id=owner_id,
        )
