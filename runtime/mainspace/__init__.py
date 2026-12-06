"""主空間最小實作：物件表、handle、gate 分發。"""

from runtime.mainspace.objects import (
    MsObject, ObjectType, Namespace, ObjectTraits, ObjectTraitsView, ObjectView, Intent,
)
from runtime.mainspace.manager import (
    Mainspace, MainspaceObservation, MainspaceServicePort, JobTombstone,
)

__all__ = [
    "MsObject", "ObjectType", "Namespace", "ObjectTraits", "ObjectTraitsView",
    "ObjectView", "Intent", "Mainspace", "MainspaceObservation", "MainspaceServicePort", "JobTombstone",
]
