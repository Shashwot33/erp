# ADR 0019 · HR data on staff directory records

Staff record access requires the people-read grant. Viewing the most recent 20 attendance events additionally requires the HR leave grant. Viewing finalized payroll totals additionally requires the staff summary grant, available by default to Owner and Admin.

Both reads create dedicated audit events. Attendance returns timestamps and check-in or check-out directions. Payroll returns the month and gross, deduction and net amounts for the newest locked payslip. Existing HR workflows control attendance and payroll changes. Directory exports retain their existing columns.
