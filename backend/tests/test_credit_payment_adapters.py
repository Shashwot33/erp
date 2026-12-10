from base64 import b64encode
from hmac import digest
from unittest.mock import patch

import pytest
from shared.finance.credit_gateways import (
    EsewaCreditGateway,
    GatewayUnavailable,
    KhaltiCreditGateway,
)


def test_esewa_form_signs_amount_order_and_merchant_and_verifies_status() -> None:
    gateway = EsewaCreditGateway("TEST-MERCHANT", "fixture-secret", True)
    handoff = gateway.initiate("order-1", 1999, "https://school.example/return")
    expected = b64encode(
        digest(
            b"fixture-secret",
            b"total_amount=19.99,transaction_uuid=order-1,product_code=TEST-MERCHANT",
            "sha256",
        )
    ).decode()
    assert handoff.url == "https://rc-epay.esewa.com.np/api/epay/main/v2/form"
    assert handoff.fields["signature"] == expected
    response = {
        "status": "COMPLETE",
        "product_code": "TEST-MERCHANT",
        "transaction_uuid": "order-1",
        "ref_id": "receipt",
        "total_amount": "19.99",
    }
    with patch("shared.finance.credit_gateways.provider_json", return_value=response) as call:
        assert gateway.verify(handoff.reference, 1999).transaction_id == "receipt"
        assert "total_amount=19.99" in call.call_args.args[0]
        response["total_amount"] = "1999"
        with pytest.raises(GatewayUnavailable):
            gateway.verify(handoff.reference, 1999)


def test_khalti_uses_stored_pidx_and_rejects_untrusted_handoff_and_refunds() -> None:
    gateway = KhaltiCreditGateway("fixture-secret", "https://school.example", True)
    started = {"pidx": "provider-order", "payment_url": "https://test-pay.khalti.com/payment"}
    with patch("shared.finance.credit_gateways.provider_json", return_value=started) as call:
        handoff = gateway.initiate("order-1", 1999, "https://school.example/return")
        assert call.call_args.kwargs["payload"]["amount"] == 1999
        started["payment_url"] = "https://other.example/payment"
        with pytest.raises(GatewayUnavailable):
            gateway.initiate("order-1", 1999, "https://school.example/return")
    response = {
        "pidx": handoff.reference,
        "status": "Completed",
        "total_amount": 1999,
        "transaction_id": "receipt",
        "refunded": False,
    }
    with patch("shared.finance.credit_gateways.provider_json", return_value=response) as call:
        assert gateway.verify(handoff.reference, 1999).transaction_id == "receipt"
        assert call.call_args.kwargs["payload"] == {"pidx": "provider-order"}
        response["refunded"] = True
        with pytest.raises(GatewayUnavailable):
            gateway.verify(handoff.reference, 1999)
