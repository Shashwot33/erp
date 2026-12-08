from hashlib import sha256
from typing import Protocol

from django.conf import settings


class SmsAdapter(Protocol):
    def send(self, destination: str, text: str, key: str) -> str: ...


class FakeSMS:
    def send(self, destination: str, text: str, key: str) -> str:
        return sha256(key.encode()).hexdigest()


class SparrowSMS:
    def send(self, destination: str, text: str, key: str) -> str:
        # TODO: Confirm merchant credentials, API fields, delivery receipts, and retry behavior.
        raise NotImplementedError("Sparrow SMS delivery is not configured.")


def sms_adapter() -> SmsAdapter:
    return FakeSMS() if settings.AUTH_FAKE_SMS_ENABLED else SparrowSMS()
