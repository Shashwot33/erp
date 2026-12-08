# 0007. School student access and enrollment history

**Status:** Accepted

The school pack reuses kernel people and contacts. An enrollment identifies the academic year and section, and its section determines the class. The tenant can activate one academic year. Teacher visibility comes from assignments in the active year. Guardians and student accounts need explicit links to a student profile. API selectors filter by these links before fetching a specific record.

Admission snapshots data against its configured form before a decision. A successful decision allows the admission service to create the person, student role, profile, and enrollment in one transaction. Transfers can produce a PDF in the worker.

Promotion inserts new enrollments and keeps the source year intact. The batch records the inserted rows and their initial versions. Rollback voids rows only while they have the original version. Excel import dry runs do not create profiles, people, or counters. School spreadsheet imports use the Openpyxl dependency already introduced for report exports. Application schemas use jsonschema and disallow reference resolution.
