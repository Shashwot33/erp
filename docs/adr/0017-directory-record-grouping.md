# ADR 0017 · Reversible directory grouping

## Decision

A directory administrator can group two existing records of the same category after identifying duplicates. The operator selects the primary record. The unfiltered directory displays the primary entry. Search, direct lookup and CSV exports continue to include original records. An operator can undo a grouping from either record.

Grouping adds a tenant-scoped link. It preserves each person's credentials, guardian relationships, payroll, ledger references and audit history. It grants no additional access. Undo voids the link so the action stays auditable. A shared contact is a review signal and never creates a link by itself.

## Scope

A person may be primary for several grouped entries in one category. Chains and cycles are rejected. Actual reconciliation of school, HR or financial records remains a separate workflow.
