# ADR 0013 · Opening fee balances

## Status

Accepted.

## Decision

Import opening balances as journal entries against the receivables and designated equity accounts. Store the student, source reference and journal entry in a tenant-scoped record. A repeated reference with the same values returns the existing balance. A repeated reference with different values fails the import. Preview and rejected batches roll back.

## Consequences

The opening balance contributes to general ledger totals. The import does not create student invoices or instalments. Reconcile migrations that require invoice-level ageing before opening collection.
