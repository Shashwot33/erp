# Payroll before F2

The original generator selects the latest salary structure effective by month end, adds fixed earnings in integer paisa, and subtracts fixed deductions or flat basis-point rules. Rules are selected by code and effective start date. Although the model labels rules as tax or SSF, both use the same flat calculation.

The original generator immediately posts the total to the ledger. It debits salary expense and credits the relevant deduction liabilities and net salary payable. The employee and normalized month form a unique key, so rerunning the generator returns the first payslip.

The original calculation does not read employment dates, attendance logs, shifts, or approved leave. It has no slab or ceiling calculation, approval before posting, PDF, or bank export.
