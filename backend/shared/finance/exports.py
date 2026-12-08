import csv
import io
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from typing import cast

from shared.finance.models import JournalEntry, JournalLine


def _npr(paisa: int) -> str:
    sign = "-" if paisa < 0 else ""
    value = abs(paisa)
    return f"{sign}{value // 100}.{value % 100:02d}"


def ledger_csv(entries: Iterable[JournalEntry]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        ("date", "source", "reference", "memo", "account_code", "account_name", "debit", "credit")
    )
    for entry in entries:
        for line in entry.lines.all():
            writer.writerow(
                (
                    entry.date.isoformat(),
                    entry.source,
                    entry.reference,
                    entry.memo,
                    line.account.code,
                    line.account.name,
                    _npr(line.debit),
                    _npr(line.credit),
                )
            )
    return output.getvalue()


def tally_xml(entries: Iterable[JournalEntry], company: str) -> bytes:
    envelope = ET.Element("ENVELOPE")
    header = ET.SubElement(envelope, "HEADER")
    ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
    body = ET.SubElement(envelope, "BODY")
    import_data = ET.SubElement(body, "IMPORTDATA")
    request_desc = ET.SubElement(import_data, "REQUESTDESC")
    ET.SubElement(request_desc, "REPORTNAME").text = "Vouchers"
    variables = ET.SubElement(request_desc, "STATICVARIABLES")
    ET.SubElement(variables, "SVCURRENTCOMPANY").text = company
    request_data = ET.SubElement(import_data, "REQUESTDATA")

    for entry in entries:
        message = ET.SubElement(request_data, "TALLYMESSAGE")
        voucher = ET.SubElement(
            message,
            "VOUCHER",
            {"VCHTYPE": "Journal", "ACTION": "Create"},
        )
        ET.SubElement(voucher, "DATE").text = entry.date.strftime("%Y%m%d")
        ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Journal"
        ET.SubElement(voucher, "VOUCHERNUMBER").text = str(entry.reference)
        ET.SubElement(voucher, "NARRATION").text = entry.memo or entry.source
        for line in entry.lines.all():
            _tally_line(voucher, line)

    return cast(bytes, ET.tostring(envelope, encoding="utf-8", xml_declaration=True))


def _tally_line(voucher: ET.Element, line: JournalLine) -> None:
    is_debit = line.debit > 0
    ledger_entry = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
    ET.SubElement(ledger_entry, "LEDGERNAME").text = line.account.name
    ET.SubElement(ledger_entry, "ISDEEMEDPOSITIVE").text = "Yes" if is_debit else "No"
    amount = -line.debit if is_debit else line.credit
    ET.SubElement(ledger_entry, "AMOUNT").text = _npr(amount)
