from dataclasses import dataclass
from enum import StrEnum
from uuid import UUID


class EventKind(StrEnum):
    GATE_SCANNED = "gate.scanned"


@dataclass(frozen=True)
class EventMessage:
    id: UUID
    aggregate_id: UUID
