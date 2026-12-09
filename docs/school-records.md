# School records

Open School, then School directory. Choose students, guardians or staff, then search by name, record code, phone or email. A guardian record shows the students linked to that person. Staff details show the active contract title and dates. The filtered CSV contains names and record codes, with a cap of 2,000 rows.

The school management permission covers student and guardian directories and the expiry watch. Staff directory access uses the people-read permission. Document metadata and downloads retain row and file authorization. Both queries and exports are audited. Payroll values, bank details, health data and document content are outside directory exports.

An authorized manager can attach a PDF that has passed the file scanner to a student and give it a type and optional expiry date. The directory expiry view includes overdue documents and documents due in the next 30 days. A record can also use an explicit days filter through the API.

## Duplicate review

Open Possible duplicates to review exact phone or case-insensitive email matches. The report counts distinct active people in the current tenant. Shared contact details are common within families. Review the records before deciding whether they represent the same person. The report does not alter profiles or links.

## In-app reminders

Create an in-app notification template and set the tenant setting `school-document-reminders` to an object with `template`, `language`, and `days`, for example `{"template":"document-due","language":"en","days":[30,7,0]}`. Templates can use `$student_number`, `$kind`, and `$expires_on`. The daily job runs at 08:15 Nepal time and sends through the existing in-app inbox to staff with the student management grant. Repeating the job for the same date does not send another reminder for the same document and recipient. Tenants without the setting receive no reminders.
