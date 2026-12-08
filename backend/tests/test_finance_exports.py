from __future__ import annotations

import csv
import io
import xml.etree.ElementTree as ET
from datetime import date
from types import SimpleNamespace
from typing import cast

from shared.finance.exports import ledger_csv, tally_xml
from shared.finance.models import JournalEntry


class RelatedRows(list[object]):
    def all(self) -> RelatedRows:
        return self


def test_ledger_csv_and_tally_xml_export_integer_paisa() -> None:
    debit = SimpleNamespace(
        account=SimpleNamespace(code="cash", name="Cash & bank"),
        debit=12345,
        credit=0,
    )
    credit = SimpleNamespace(
        account=SimpleNamespace(code="income", name="Tuition"),
        debit=0,
        credit=12345,
    )
    entry = SimpleNamespace(
        date=date(2026, 4, 14),
        source="invoice",
        reference="invoice-1",
        memo="School fees",
        lines=RelatedRows([debit, credit]),
    )
    rows = cast(list[JournalEntry], [entry])

    csv_rows = list(csv.reader(io.StringIO(ledger_csv(rows))))
    assert csv_rows[1][-2:] == ["123.45", "0.00"]
    assert csv_rows[2][-2:] == ["0.00", "123.45"]

    document = ET.fromstring(tally_xml(rows, "School & Sons"))
    assert document.findtext(".//SVCURRENTCOMPANY") == "School & Sons"
    assert document.findtext(".//VOUCHER/DATE") == "20260414"
    amounts = document.findall(".//ALLLEDGERENTRIES.LIST/AMOUNT")
    assert [amount.text for amount in amounts] == ["-123.45", "123.45"]
