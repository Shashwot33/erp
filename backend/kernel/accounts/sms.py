from collections import deque
from dataclasses import dataclass
from typing import Protocol

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


class SmsAdapter(Protocol):
    def send_code(self, phone: str, code: str) -> None: ...


@dataclass(frozen=True)
class SmsMessage:
    phone: str
    code: str


class FakeSmsAdapter:
    def __init__(self) -> None:
        self.outbox: deque[SmsMessage] = deque(maxlen=100)

    def send_code(self, phone: str, code: str) -> None:
        self.outbox.append(SmsMessage(phone, code))


fake_sms = FakeSmsAdapter()


def sms_adapter() -> SmsAdapter:
    if settings.AUTH_FAKE_SMS_ENABLED:
        return fake_sms
    raise ImproperlyConfigured("Configure an SMS adapter before enabling SMS authentication.")
