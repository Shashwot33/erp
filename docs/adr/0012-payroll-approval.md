# 0012. Payroll snapshots, approval, and export

**Status:** Accepted

A generation request returns an existing employee and month snapshot when one is present. A draft stores calculated amounts and ledger account IDs. A different authorized user approves a staff-generated draft. Locking posts the approved snapshot through finance and applies the finance period lock. A database trigger prevents subsequent updates or deletes. Previously posted payslips become locked during migration.

An optional salary attendance policy identifies workdays, dated nonworking days, lateness grace, and deduction rates. Contracts determine eligible days. An approved unpaid leave day reduces salary once, and approved paid leave does not incur an absence charge. For a policy with fewer eligible days than scheduled days, full-month earnings are prorated using integer paisa and half-up rounding.

Configured SSF, CIT and TDS rules support effective date ranges, a wage ceiling, a flat rate or progressive slabs, and a liability account. Salary structures choose the rules to apply against the adjusted monthly base. No automatic annual tax reconciliation or government filing is implied.

The payroll worker renders English or Nepali PDFs from locked snapshots. Bank export includes locked positive payouts and fails when bank details are missing. Bank details are encrypted with a dedicated derivation of the deployment key. Audit events log access without including the account number. See [needs human verification](../needs-human-verification.md) before pilot use.
