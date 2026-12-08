from dataclasses import dataclass
from datetime import date
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True)
class DeviceMark:
    event_id: str
    enrollment_id: UUID
    day: date


class AttendanceDevice(Protocol):
    def parse(self, event: dict[str, str]) -> DeviceMark: ...


class FakeAttendanceDevice:
    def parse(self, event: dict[str, str]) -> DeviceMark:
        return DeviceMark(
            event["event_id"], UUID(event["enrollment_id"]), date.fromisoformat(event["day"])
        )
