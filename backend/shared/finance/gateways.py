from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol


@dataclass(frozen=True)
class GatewayPayment:
    reference: str
    amount: int
    confirmed: bool


class Gateway(Protocol):
    def initiate(self, order: str, amount: int) -> GatewayPayment: ...
    def verify(self, reference: str) -> GatewayPayment: ...
    def parse_webhook(self, body: bytes, signature: str) -> GatewayPayment: ...


class FakeGateway:
    def __init__(self) -> None:
        self.payments: dict[str, GatewayPayment] = {}

    def initiate(self, order: str, amount: int) -> GatewayPayment:
        reference = sha256(order.encode()).hexdigest()
        existing = self.payments.setdefault(reference, GatewayPayment(reference, amount, False))
        if existing.amount != amount:
            raise ValueError("This gateway order already has a different amount.")
        return existing

    def confirm(self, reference: str) -> None:
        payment = self.payments[reference]
        self.payments[reference] = GatewayPayment(reference, payment.amount, True)

    def verify(self, reference: str) -> GatewayPayment:
        return self.payments[reference]

    def parse_webhook(self, body: bytes, signature: str) -> GatewayPayment:
        if signature != "fake-test-signature":
            raise ValueError("Invalid fake webhook signature.")
        return self.verify(body.decode())


class UnconfiguredGateway:
    def initiate(self, order: str, amount: int) -> GatewayPayment:
        raise NotImplementedError("Provider initiation requires approved API documentation.")

    def verify(self, reference: str) -> GatewayPayment:
        raise NotImplementedError("Provider verification requires approved API documentation.")

    def parse_webhook(self, body: bytes, signature: str) -> GatewayPayment:
        raise NotImplementedError("Provider webhook verification requires signing documentation.")


class EsewaGateway(UnconfiguredGateway):
    # TODO: Obtain merchant credentials, test URLs, and signature specifications.
    pass


class KhaltiGateway(UnconfiguredGateway):
    # TODO: Obtain merchant credentials, test URLs, and verified response fields.
    pass


class ConnectIpsGateway(UnconfiguredGateway):
    # TODO: Obtain bank onboarding details, test credentials, and signing specifications.
    pass
