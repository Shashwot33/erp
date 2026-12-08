from kernel.accounts.serializers import InputSerializer
from rest_framework import serializers

from shared.finance.models import (
    Account,
    ChargeItem,
    FiscalYear,
    Invoice,
    JournalEntry,
    JournalLine,
    Payment,
)


class AccountOutput(serializers.ModelSerializer[Account]):
    class Meta:
        model = Account
        fields = ("id", "code", "name", "kind", "parent_id")


class ChargeOutput(serializers.ModelSerializer[ChargeItem]):
    class Meta:
        model = ChargeItem
        fields = ("id", "name", "default_price", "income_account_id", "tax_rule_id")


class InvoiceOutput(serializers.ModelSerializer[Invoice]):
    class Meta:
        model = Invoice
        fields = ("id", "customer_id", "number", "due_on", "issued_on", "status", "total")


class PaymentOutput(serializers.ModelSerializer[Payment]):
    class Meta:
        model = Payment
        fields = ("id", "customer_id", "method_id", "date", "amount", "receipt_number")


class EntryOutput(serializers.ModelSerializer[JournalEntry]):
    class Meta:
        model = JournalEntry
        fields = ("id", "date", "source", "reference", "memo", "reverses_id")


class JournalLineOutput(serializers.ModelSerializer[JournalLine]):
    date = serializers.DateField(source="entry.date")
    reference = serializers.UUIDField(source="entry.reference")
    memo = serializers.CharField(source="entry.memo")
    account_code = serializers.CharField(source="account.code")
    account_name = serializers.CharField(source="account.name")

    class Meta:
        model = JournalLine
        fields = (
            "id",
            "entry_id",
            "date",
            "reference",
            "memo",
            "account_id",
            "account_code",
            "account_name",
            "debit",
            "credit",
        )


class LineInput(InputSerializer):
    charge_id = serializers.UUIDField()
    quantity = serializers.IntegerField(default=1, min_value=1, max_value=1000000)
    unit_price = serializers.IntegerField(required=False, min_value=0, max_value=2**63 - 1)
    discount_rule_id = serializers.UUIDField(required=False)
    approval_id = serializers.UUIDField(required=False)


class InvoiceInput(InputSerializer):
    customer_id = serializers.UUIDField()
    due_on = serializers.DateField()
    lines = LineInput(many=True, min_length=1, max_length=100)  # type: ignore[call-arg]


class AllocationInput(InputSerializer):
    invoice_id = serializers.UUIDField()
    amount = serializers.IntegerField(min_value=1, max_value=2**63 - 1)


class PaymentInput(InputSerializer):
    customer_id = serializers.UUIDField()
    method_id = serializers.UUIDField()
    amount = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    allocations = AllocationInput(many=True, max_length=100, default=list)  # type: ignore[call-arg]


class RefundInput(InputSerializer):
    amount = serializers.IntegerField(min_value=1, max_value=2**63 - 1)
    reason = serializers.CharField(max_length=200)


class FiscalInput(InputSerializer):
    code = serializers.SlugField(max_length=20)
    starts_on = serializers.DateField()
    ends_on = serializers.DateField()


class FiscalOutput(serializers.ModelSerializer[FiscalYear]):
    class Meta:
        model = FiscalYear
        fields = ("id", "code", "starts_on", "ends_on")


class DateRange(InputSerializer):
    start = serializers.DateField()
    end = serializers.DateField()


class LedgerRange(DateRange):
    account = serializers.UUIDField(required=False)


class AsOf(InputSerializer):
    as_of = serializers.DateField()


class ReportOutput(InputSerializer):
    results = serializers.ListField(child=serializers.DictField())
