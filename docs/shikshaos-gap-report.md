# ShikshaOS School-Only Gap Audit

Date: 2026-12-08

## Scope and status

This is the S0 inspection only. No application code or configuration was changed for this audit. `docs/shikshaos-gap-report.md` is the only file added for this task.

The worktree is not clean. In particular, portal-related backend and frontend files are uncommitted; the portal models are installed in Django settings but do not have migrations or RLS migrations. See [status-report.md](./status-report.md) for the earlier setup and validation results. Treat the portal status below as present in the worktree, not delivered on the `codex/school-parent-portal` branch.

Status definitions:

- **Done**: the requested capability is substantially implemented in the inspected code.
- **Partial**: a related foundation exists, but important requested behavior is missing.
- **Missing**: no implementation was found.

## Tenant and school configuration

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Tenant identity, plan, status, generic settings | Partial | `backend/kernel/tenancy/models.py` (`Tenant`) | Plan is a string and generic JSON settings exist, but there is no onboarding/configuration UI or concrete ShikshaOS configuration schema. |
| Campus Wi-Fi IP/CIDRs, latitude/longitude, geofence radius | Missing | No matching fields or setting keys found | Add validated tenant configuration and trusted-proxy handling before teacher check-in. |
| Fiscal lock date | Missing | `backend/kernel/tenancy/models.py`; `backend/shared/finance/services.py` | No `fiscal_year_locked_until` setting or rejection of postings before/at a locked date. |
| PAN/VAT number | Missing | `backend/kernel/tenancy/models.py` | No school tax registration field. |
| Gateway and messaging configuration per school | Partial | `backend/kernel/tenancy/models.py` (`Tenant.settings`); `backend/shared/finance/gateways.py`; `backend/shared/notify/adapters.py` | Generic settings do not provide configured provider selection, credentials, or verified adapter behavior. Provider integrations remain stubs. |
| Per-tenant feature flags | Partial | `backend/kernel/tenancy/models.py` (`FeatureFlag`) | The model exists, but no feature-gate lookup/use was found in the backend. |

## Authentication, roles, audit, and security rules

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Tenant-scoped authentication, default-deny permissions | Done | `backend/kernel/accounts/`, `backend/kernel/rbac/`, `backend/config/permissions.py` | The ShikshaOS-specific roles and privileged-role enforcement below are missing. |
| Required roles: SUPER_ADMIN, PRINCIPAL, ACCOUNTANT, COORDINATOR, TEACHER, STUDENT, PARENT, CANTEEN_VENDOR, GATE_OPERATOR, NURSE | Partial | `backend/kernel/rbac/services.py` (`DEFAULT_ROLES`) | Current seeded roles are owner, admin, accountant, teacher, parent, student, receptionist. Six required roles are absent and other role names do not match the ShikshaOS list. |
| Mandatory TOTP for privileged roles | Partial | `backend/kernel/accounts/services.py`; `backend/kernel/accounts/views.py` | TOTP setup/login exists and is optional per user. No role-based requirement for SUPER_ADMIN, PRINCIPAL, or ACCOUNTANT was found. |
| Append-only audit log | Done | `backend/kernel/audit/models.py`; `backend/kernel/audit/signals.py`; `backend/kernel/tenancy/migrations/0002_row_security.py`; `backend/kernel/tenancy/rls.py` | Model writes reject updates, and the append-only RLS policy gives the runtime role no update/delete policy. No separately named `AuditLog` exists; this is implemented as `AuditEvent`. |
| Signed/replay-protected webhooks and raw payload logs | Missing | No payment or messaging webhook endpoints found | Add signature verification, timestamp/replay window, idempotency, raw payload retention, and audit records after provider requirements are confirmed. |

## SIS, guardians, skill records, and clinic

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Student profile, enrollment, guardian relationships | Partial | `backend/packs/school/students/models.py`; `backend/packs/school/students/services.py` | Student and guardian records exist, but import does not create linked accounts or automatically group siblings by guardian contact. |
| Bulk student CSV import with preview and errors | Partial | `backend/packs/school/students/imports.py`; `backend/packs/school/students/views.py` | Import accepts an Excel workbook, not CSV. It handles basic student fields only; no guardian/user creation or sibling linking. |
| Skill Passport, teacher verification, signed QR verification, printable PDF | Missing | No skill/passport models or endpoints found | Add consent-aware records, verifier workflow, signed public verification, and PDF output. |
| Clinic, allergies, medication, parent notifications | Missing | `backend/kernel/people/models.py` has general person fields, but no clinic or allergy module | Add a restricted clinical data model, NURSE permission, emergency visibility rules, consent/retention policy, and notifications. |

## Attendance and family communications

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Student attendance marking and period field | Partial | `backend/packs/school/attendance/models.py`; `backend/packs/school/attendance/services.py`; `backend/packs/school/attendance/views.py` | Period is supported, but there is no timetable slot validation or teacher period check-in. The roster returns blank for unmarked records; it does not default to present. |
| Offline attendance queue | Missing | `frontend/apps/admin/src/SchoolOperations.tsx` | Current screen submits immediately and has no offline queue or reconnect synchronization. |
| Gate face recognition, consent, stranger alert, non-face flow | Missing | No biometric or gate app found | No consent, encrypted embeddings, retention/delete path, QR/RFID fallback, or stranger-alert review. |
| 15-minute absent grace dispatcher and approved-leave suppression | Partial | `backend/config/settings/base.py` (5-minute periodic notification task); `backend/packs/school/attendance/tasks.py`; `backend/packs/school/attendance/services.py` (`absent_alerts`) | Existing absence alerts use a configured daily cutoff and send SMS only. No 15-minute delayed task, approved-leave suppression, corrected-attendance cancellation, or per-channel dispatch. |
| Idempotent notification dispatch | Partial | `backend/shared/notify/models.py` (`Message` unique tenant/key); `backend/shared/notify/services.py` | A message key deduplicates queued messages and delivery passes a stable adapter key. Provider behavior is not verified, and WhatsApp/Viber are absent. |
| SMS, WhatsApp, Viber, and email preference/fallback sequence | Partial | `backend/shared/notify/models.py`; `backend/shared/notify/adapters.py`; `backend/kernel/accounts/sms.py` | SMS fake and unconfigured Sparrow adapter plus email exist. No WhatsApp or Viber adapters, multi-channel fallback policy, or dispatch evidence/risk review. |
| WhatsApp concierge: FEE, RESULT, BUS, LEAVE | Missing | No bot webhook, command parser, or conversation model found | Add guardian/children mapping, safe ambiguity handling, limits, conversation audit, signed webhook, and feature-specific permissions. |
| Teacher IP/geofence check-in and human-reviewed risk signal | Missing | No teacher check-in implementation or campus settings found | Store evidence and risk score for review; do not treat IP/GPS as proof. |
| Period-level attendance | Partial | `backend/packs/school/attendance/models.py` (`AttendanceRecord.period`) | Records can have a period string, but there is no timetable integration or period-level workflow. |
| Substitute matcher and assignment notifications | Missing | `backend/packs/school/academics/models.py` has teacher assignments only | No availability scoring, explanation, substitute assignment, or notification workflow. |

## Finance, billing, and payroll

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Double-entry ledger, service validation, database balance check, immutable posted rows, reversals | Done | `backend/shared/finance/models.py`; `backend/shared/finance/services.py` (`post_journal`, `reverse_journal`); `backend/shared/finance/migrations/0002_ledger_constraints.py` | Fiscal date locking is not implemented. |
| Idempotent payment create and concurrent allocation protection | Partial | `backend/shared/finance/models.py` (`Payment.idempotency_key`); `backend/shared/finance/services.py`; `backend/shared/finance/views.py` | Payment create uses a unique key and locks invoices. No shared idempotency response store or webhook callback implementation. |
| Automatic billing on the first of each BS month | Partial | `backend/packs/school/fees/models.py`; `backend/packs/school/fees/services.py` (`prepare_run`, `generate_fees`); `backend/kernel/i18n/calendars.py` | Fee runs are idempotent by configured period, but billing is manually initiated and has no BS-month scheduler, transport/hostel integration, or monthly dry-run report. |
| eSewa/Khalti/ConnectIPS/Fonepay adapters and callbacks | Partial | `backend/shared/finance/gateways.py`; `backend/shared/finance/models.py`; `backend/packs/school/fees/services.py` | Fake checkout exists for eSewa/Khalti/ConnectIPS. Real adapters are stubs; Fonepay has a payment-method kind but no gateway adapter. No callback/webhook endpoints or replay protection. |
| Three-installment EMI plan and nudges | Missing | No installment model, service, or UI found | Add plan math, payment-to-installment allocation, broken-plan policy, locked balance changes, and notification schedule. |
| Tally XML and Excel/CSV voucher export | Missing | `backend/shared/finance/documents.py` contains invoice/payment documents only | No accounting export format or accountant validation note. |
| Configurable payroll rules | Partial | `backend/shared/hr/models.py` (`PayrollRule`, `SalaryStructure`); `backend/shared/hr/services.py` | Percentage rules and itemized component JSON exist, including generic tax/SSF kinds. No effective-date slabs, ceilings, confirmed SSF/CIT/TDS logic, or teacher attendance calculations. |
| Payroll approve/lock, payslip PDF, bank export, annual tax statement | Partial | `backend/shared/hr/models.py`; `backend/shared/hr/services.py`; `backend/shared/hr/views.py` | Payslip generation posts to finance and is unique per employee/month. Approval/locking workflow, PDF, bank transfer file, annual statement, and attendance-based calculation are absent. |

## Operations: transport, canteen, assets, lost and found

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| School transport and GPS ingest/live locations | Missing | No `packs/school/transport` app found | No GPS ingest, Redis positions, overspeed, ETA, or stop-arrival alert. |
| Fuel refill tracking/anomaly review | Missing | No vehicle fuel models or service found | No baseline, anomaly score, explanation, or review queue. |
| Canteen wallet, limits, blocks, POS validation, vendor settlement | Missing | No canteen app or wallet model found | No append-only student wallet, concurrent purchase locking, parent restrictions, vendor role, or finance settlement. |
| QR asset checkout and return | Missing | `backend/shared/inventory/` contains only `README.md`, `apps.py`, and `__init__.py` | Inventory is an empty scaffold; no school asset registry, QR labels, checkout, return, overdue, or damage tracking. |
| Photo lost and found | Missing | No lost/found app found | No item photo posting, search, claim verification, or staff approval. |

## Exams, question bank, and AI-assisted learning

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Configurable exams, grading, marksheets, locking, publication | Partial | `backend/packs/school/exams/models.py`; `backend/packs/school/exams/services.py`; `backend/packs/school/exams/exports.py` | Core exam workflow exists. There is no encrypted paper vault, scheduled release, or required principal TOTP approval. |
| Configurable GPA/grade bands and example data | Partial | `backend/packs/school/exams/models.py`; `backend/packs/school/exams/management/commands/seed_example_grading.py` | GPA mode and configurable bands exist. No confirmed NEB formula/weighting rules or certificates with QR verification. Existing example grading must remain clearly marked as example. |
| Question bank with chapter/Bloom/frequency/recency weights | Missing | No questionbank app found | No question bank models, weighted generator, or reuse into homework/quizzes. |
| OMR with perspective warp, review, and measured accuracy | Missing | No OpenCV/OMR implementation or OMR fixtures found | Requires school-provided sample scans, review UI, and honest measured accuracy results. |
| Early-warning radar and adaptive homework | Missing | No insights/risk scoring module found | No transparent risk score, reasons, counselor assignment, intervention tracking, or reviewed practice-set generation. The uncommitted `homework` app is not an adaptive questionbank implementation. |
| Nepali/English voice and text co-pilot with allowlisted tools and audited actions | Missing | No copilot module or tool framework found | No speech adapter, tool allowlist, role-scoped reads, confirmation flow, AI action audit, or tenant kill switch. |
| Alumni portal | Missing | No alumni models or routes found | No graduated alumni profiles, opt-in directory, mentorship, or finance contributions. |

## Cross-cutting ShikshaOS rules and UI

| Feature | Status | Where in code | What is missing |
| --- | --- | --- | --- |
| Idempotency keys for payments, notifications, and bulk fee runs | Partial | `backend/shared/finance/models.py`; `backend/shared/notify/models.py`; `backend/packs/school/fees/models.py`; `backend/packs/school/attendance/models.py` | These flows have local unique keys. There is no general idempotency response store; no wallet or webhook flows exist. |
| Transaction locks around existing balance/posting flows | Partial | `backend/shared/finance/services.py`; `backend/shared/notify/services.py`; `backend/packs/school/fees/services.py` | Existing payment, SMS credit, invoice, and fee-run code uses atomic transactions/row locks. Other ShikshaOS balance features do not exist yet. |
| Tenant RLS and tenant-isolation tests | Partial | `backend/kernel/tenancy/rls.py`; tenant RLS migrations in kernel/shared/school; `backend/tests/test_kernel.py` | Existing apps have RLS and tests. The uncommitted `notices`, `homework`, and `portal` models have no migrations/RLS; the last observed full test run failed during test schema creation. |
| Ruff, mypy, import-linter, and tests in CI | Partial | `.github/workflows/ci.yml`; `pyproject.toml`; `backend/tests/` | CI commands exist. The last observed local run had Ruff, mypy, and test failures in the dirty portal worktree. Import-linter passed. |
| Navy sidebar, light/dark mode, semantic colors | Partial | `frontend/apps/admin/src/styles.css`; `frontend/apps/admin/src/controls.ts`; `frontend/apps/admin/src/App.tsx` | Current primary color is green; no dark theme or role-aware sidebar found. |
| Tabular numbers, Indian NPR grouping, BS and AD together | Partial | `frontend/apps/admin/src/SchoolOperations.tsx`; `frontend/apps/admin/src/People.tsx`; `backend/kernel/i18n/` | Currency uses `Intl.NumberFormat` with NPR, but an Indian grouping format guarantee and consistent tabular numerals were not found. BS conversion exists; showing both BS and AD together is not consistently implemented. |
| Three-click top workflows and role-specific navigation | Missing | `frontend/apps/admin/src/App.tsx` and screen components | No UX audit or measured click counts. Sidebar only switches between general school and people screens. |
| Human-verified Nepal-specific tax, payroll, grading rules | Partial | `backend/shared/hr/models.py`; `backend/packs/school/exams/management/commands/seed_example_grading.py` | Values are configurable in places and example grading is labelled. `docs/needs-human-verification.md` does not exist, so assumptions and validation questions are not consolidated. |
| Third-party integrations use adapters/fakes and explicit TODOs | Partial | `backend/shared/finance/gateways.py`; `backend/shared/notify/adapters.py`; `backend/kernel/accounts/sms.py` | Payment and SMS patterns include fakes and TODOs. WhatsApp, Viber, Fonepay, biometric, and AI adapters are absent. |

## Contradictions with the ShikshaOS AGENTS.md addendum

The addendum has not been appended to `AGENTS.md` in this audit. Comparing its rules to the current code:

1. **Idempotency:** payment, notification, fee run, and attendance device paths have local unique keys. No webhook or wallet exists; provider deduplication behavior is unverified.
2. **Concurrency:** existing payment allocations, credit changes, fee generation, and ledger posting use atomic transactions and row locks in relevant services. New balances/installment/stock flows are absent.
3. **Ledger immutability:** posted journal entry/line rows are append-only and reversal support exists. Fiscal lock enforcement is missing.
4. **Audit immutability:** model writes reject updates and runtime RLS denies update/delete. The event table is tenant-scoped and append-only to the runtime role.
5. **Roles and privileged TOTP:** the required ShikshaOS role set is incomplete; privileged-role TOTP is not mandatory.
6. **Webhooks:** no signed callback/webhook implementation was found.
7. **Biometric/minor privacy:** no face data processing was found, so consent, encryption, retention, and delete-request flows do not exist.
8. **Location risk signals:** no IP/GPS check-in evidence or human review queue was found.
9. **AI safety:** no AI tool execution exists; the allowlist, confirmation, and AI audit controls are absent.
10. **UI standard:** current green primary palette and lack of dark mode conflict with the requested navy/light-dark system. Number formatting and workflow click counts are incomplete.
11. **Nepal-specific rules:** no `docs/needs-human-verification.md`; keep unknown tax, SSF, CIT, TDS, and NEB rules unseeded until confirmed. The existing grading example is labelled as example.
12. **Provider details:** available real payment/SMS integrations remain TODO stubs. Other named providers have no adapter. Do not invent credentials or API semantics.

## Recommended build order and rough size

Estimates are for implementation plus tests/docs, not elapsed calendar time. Items marked as prerequisite should precede dependent modules. Do not start biometric or AI implementation before the prompt-required ADR approval.

| Order | Gap/workstream | Size | Dependency or reason |
| --- | --- | --- | --- |
| 1 | Commit/reconcile portal work, create its migrations and RLS, restore green tests/lint/type/schema checks | Medium | Stabilize the baseline and branch before adding more modules. |
| 2 | Tenant configuration schema, feature-flag enforcement, missing role seeds, mandatory TOTP policy, and human-verification docs | Medium | Shared prerequisites for school modules and safe pilot configuration. |
| 3 | SIS CSV importer with preview, user/guardian creation, sibling linking, and tests | Medium | Reuses existing SIS and guardian services. |
| 4 | Attendance offline queue, default-present policy decision, 15-minute absence dispatcher, leave suppression, and channel adapters/fakes | Medium | Confirm default-present and notification fallback behavior with the school. Provider credentials/templates remain external prerequisites. |
| 5 | Fiscal lock, end-to-end idempotency, BS billing scheduler, EMI, and Tally export | Large | Extends shared ledger and school fees; accountant must confirm lock policy and Tally version/export requirements. |
| 6 | Payroll approval/lock, attendance input, configurable slabs, outputs | Large | Needs human confirmation of SSF/CIT/TDS rules before production values. |
| 7 | Teacher check-in, period attendance, substitute matcher | Medium | Depends on campus IP/CIDR/geofence configuration and a timetable source. |
| 8 | Transport GPS, fuel anomaly review, canteen wallet/settlement, QR assets, lost and found | Large | Several distinct apps and operational integrations; each should be independently feature-flagged. |
| 9 | Question bank, encrypted exam vault, OMR, NEB-configurable certificates | Large | OMR requires real sample scans; grading and vault operational policy need school approval. |
| 10 | Clinic/allergy tracker and Skill Passport | Medium | Sensitive student health/consent data needs explicit access, retention, and notification policy. |
| 11 | Early-warning radar and adaptive homework | Large | Depends on stable attendance, exams, fee, and question-bank data; risk scoring must remain explainable and human reviewed. |
| 12 | Alumni portal | Medium | Depends on graduation status and school policy for directory opt-in and contributions. |
| 13 | Co-pilot and biometric gate recognition | Large | Co-pilot requires tool-safety ADR approval; gate recognition requires privacy ADR approval and legal advice before implementation. |
| 14 | UI system and top-15 workflow UX audit | Medium | Best after the core feature screens and role set stabilize. |
| 15 | School-only release readiness, including load, threat, restore, integration, and human-rule checks | Large | Final gate after applicable features and staging evidence exist. |
