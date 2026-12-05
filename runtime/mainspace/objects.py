"""主空間物件模型（卷四 §1, §4.3）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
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
        return MsObject(
            obj_id=str(uuid.uuid4()),
            obj_type=obj_type,
            namespace=namespace,
            name=name,
            traits=traits or ObjectTraits(),
            data=data or {},
            _owner_id=owner_id,
        )
