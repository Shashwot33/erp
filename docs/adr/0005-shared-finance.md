# 0005. Journal posting, balances, and sequence allocation

**Status:** Accepted

Post all money as integer paisa. Invoice issue debits accounts receivable and credits income and configured tax liability. Customer payments debit the payment asset account and credit customer advances. Allocation moves advances to accounts receivable. A void reverses the original journal and releases live allocations back to the customer's advance balance. Refunds can draw on unused advances.

PostgreSQL checks each journal line and checks the aggregate journal at transaction end. Posted ledger rows are immutable. Application services validate totals before writing. Fiscal periods require explicit dates. Invoices and receipts allocate numbers under a transaction row lock, so a failed posting does not consume a number. Payment idempotency checks a fingerprint of the original request under a tenant-specific transaction lock.

Government and institutional choices require a human decision. A Nepal accountant must confirm VAT registration and rates, taxable charge categories, treatment of discounts and fines, acceptable fiscal period boundaries, legal invoice and receipt numbering, and whether a particular void or refund requires a credit note. The project seeds no official rules.

WeasyPrint renders English and Nepali documents in the Celery worker. Hypothesis exercises the posting invariant over generated amounts. The eSewa, Khalti, and ConnectIPS adapters remain stubs until verified provider specifications are available.
