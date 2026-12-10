import json
from base64 import b64encode
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from hmac import digest
from typing import Any, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class GatewayUnavailable(Exception):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


def provider_json(
    url: str, *, key: str = "", payload: dict[str, object] | None = None
) -> dict[str, Any]:
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = f"Key {key}"
    try:
        try:
            with build_opener(NoRedirect()).open(
                Request(url, data=data, headers=headers), timeout=8
            ) as response:
                body = response.read(65537)
        except HTTPError as exc:
            if exc.code != 400:
                raise
            body = exc.read(65537)
        if len(body) > 65536:
            raise GatewayUnavailable
        value = json.loads(body, parse_float=Decimal)
    except (URLError, TimeoutError, ValueError) as exc:
        raise GatewayUnavailable from exc
    if not isinstance(value, dict):
        raise GatewayUnavailable
    return value


@dataclass(frozen=True)
class Handoff:
    reference: str
    url: str
    fields: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class Verification:
    status: str
    amount: int = 0
    transaction_id: str = ""


class CreditGateway(Protocol):
    def initiate(self, order: str, amount: int, return_url: str) -> Handoff: ...
    def verify(self, reference: str, amount: int) -> Verification: ...


def rupees(paisa: int) -> str:
    return f"{paisa // 100}.{paisa % 100:02d}"


@dataclass(frozen=True)
class EsewaCreditGateway:
    product: str
    secret: str
    sandbox: bool

    def initiate(self, order: str, amount: int, return_url: str) -> Handoff:
        total = rupees(amount)
        signed = f"total_amount={total},transaction_uuid={order},product_code={self.product}"
        fields = {
            "amount": total,
            "total_amount": total,
            "tax_amount": "0",
            "product_service_charge": "0",
            "product_delivery_charge": "0",
            "transaction_uuid": order,
            "product_code": self.product,
            "success_url": return_url,
            "failure_url": return_url,
            "signed_field_names": "total_amount,transaction_uuid,product_code",
            "signature": b64encode(
                digest(self.secret.encode(), signed.encode(), "sha256")
            ).decode(),
        }
        host = "rc-epay.esewa.com.np" if self.sandbox else "epay.esewa.com.np"
        return Handoff(order, f"https://{host}/api/epay/main/v2/form", fields)

    def verify(self, reference: str, amount: int) -> Verification:
        host = "rc.esewa.com.np" if self.sandbox else "esewa.com.np"
        query = urlencode(
            {
                "product_code": self.product,
                "transaction_uuid": reference,
                "total_amount": rupees(amount),
            }
        )
        payload = provider_json(f"https://{host}/api/epay/transaction/status/?{query}")
        if (
            payload.get("transaction_uuid") != reference
            or payload.get("product_code") != self.product
        ):
            raise GatewayUnavailable
        status = payload.get("status")
        if status != "COMPLETE":
            if status in ("CANCELED", "FULL_REFUND", "PARTIAL_REFUND"):
                return Verification("closed")
            return Verification("missing" if status == "NOT_FOUND" else "pending")
        try:
            paid = Decimal(str(payload.get("total_amount")).replace(",", "")) * 100
            if not paid.is_finite() or paid != amount:
                raise GatewayUnavailable
        except InvalidOperation as exc:
            raise GatewayUnavailable from exc
        reference_id = payload.get("ref_id")
        if not isinstance(reference_id, str) or not 0 < len(reference_id) <= 128:
            raise GatewayUnavailable
        return Verification("paid", amount, reference_id)


@dataclass(frozen=True)
class KhaltiCreditGateway:
    secret: str
    origin: str
    sandbox: bool

    @property
    def api(self) -> str:
        host = "dev.khalti.com" if self.sandbox else "khalti.com"
        return f"https://{host}/api/v2/epayment"

    def initiate(self, order: str, amount: int, return_url: str) -> Handoff:
        payload = provider_json(
            f"{self.api}/initiate/",
            key=self.secret,
            payload={
                "purchase_order_id": order,
                "purchase_order_name": "School wallet credit invoice",
                "amount": amount,
                "return_url": return_url,
                "website_url": self.origin,
            },
        )
        reference = payload.get("pidx")
        url = payload.get("payment_url")
        if (
            not isinstance(reference, str)
            or not 0 < len(reference) <= 128
            or not isinstance(url, str)
        ):
            raise GatewayUnavailable
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc not in {
            "pay.khalti.com",
            "test-pay.khalti.com",
        }:
            raise GatewayUnavailable
        return Handoff(reference, url)

    def verify(self, reference: str, amount: int) -> Verification:
        payload = provider_json(f"{self.api}/lookup/", key=self.secret, payload={"pidx": reference})
        if payload.get("pidx") != reference:
            raise GatewayUnavailable
        status = payload.get("status")
        if status != "Completed":
            return Verification(
                "closed" if status in ("Expired", "User canceled", "Refunded") else "pending"
            )
        txn = payload.get("transaction_id")
        if (
            payload.get("refunded") is not False
            or payload.get("total_amount") != amount
            or type(payload.get("total_amount")) is not int
            or not isinstance(txn, str)
            or not 0 < len(txn) <= 128
        ):
            raise GatewayUnavailable
        return Verification("paid", amount, txn)
