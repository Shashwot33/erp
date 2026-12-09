# School records

Open School, then School directory. Choose students, guardians or staff, then search by name, record code, phone or email. A guardian record shows the students linked to that person. Staff details show the active contract title and dates. Authorized staff can add qualifications and archive older entries. The audit log retains the archived entries. The filtered CSV contains names and record codes, with a cap of 2,000 rows.

In a staff record, use Teaching assignments to link an active sign-in account from the same school by email or phone. The directory shows the account's existing subjects, classes, sections and academic years. Clearing the link removes those assignments from the staff record view. Use Academic setup to manage the assignments themselves. See [ADR 0018](adr/0018-staff-account-link.md).

Staff records show up to 20 recent check-ins and check-outs to users with the HR leave grant. The separate `hr.staff_summary` grant shows the latest finalized payslip totals only. Owner and Admin receive this grant by default. For an existing school, run `python backend/manage.py seed_roles <tenant-slug>` to refresh system grants. Attendance and payroll reads are audited separately.

The school management permission covers student and guardian directories and the expiry watch. Staff directory access uses the people-read permission. Document metadata and downloads retain row and file authorization. Both queries and exports are audited. Payroll values, bank details, health data and document content are outside directory exports.

An authorized manager can attach a PDF that has passed the file scanner to a student and give it a type and optional expiry date. The directory expiry view includes overdue documents and documents due in the next 30 days. A record can also use an explicit days filter through the API.

## Duplicate review

Open Possible duplicates to review exact phone or case-insensitive email matches. The report counts distinct active people in the current tenant. Shared contact details are common within families. Review the records before deciding whether they represent the same person. Open the primary profile from the search results. Select the secondary profile and use Confirm grouping. Use Undo grouping from either profile to restore both entries in the default listing. Original profiles stay searchable, and the grouping records remain available in the audit log. See [the grouping decision](adr/0017-directory-record-grouping.md).

## In-app reminders

Create an in-app notification template and set the tenant setting `school-document-reminders` to an object with `template`, `language`, and `days`, for example `{"template":"document-due","language":"en","days":[30,7,0]}`. Templates can use `$student_number`, `$kind`, and `$expires_on`. The daily job runs at 08:15 Nepal time and sends through the existing in-app inbox to staff with the student management grant. Repeating the job for the same date does not send another reminder for the same document and recipient. Tenants without the setting receive no reminders.


## Family notification preferences

In the Family Portal, open **Notification preferences** to choose SMS and email for school notifications addressed to your account. Preferences are private to the signed-in account and current tenant. The notification worker checks them before dispatch, including messages already queued. Existing defaults remain enabled until changed. Verification codes use the separate sign-in flow.
