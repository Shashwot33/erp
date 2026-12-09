# ShikshaOS status report

## Verified baseline · 2026-12-09

Local checks on the assistant stack with the baseline isolation and seeded-role tests:

- PostgreSQL 16 fresh test schema and migration drift check passed.
- Ruff lint and format, mypy, Import Linter, and OpenAPI validation passed.
- Pytest passed 63 tests. WeasyPrint still emits a HarfBuzz-Subset deprecation warning on PDF rendering.
- Frontend ESLint, one Vitest test, both production builds, and six Chromium Playwright tests passed.
- Accountant, Teacher, Parent, Principal and Coordinator receive their existing module grants. Nurse, Gate Operator and Canteen Vendor have default-deny roles with no applicable module grants at this baseline.

## Historical report

The previous investigation is retained below for context.

# School ERP Status Report

Date: 2026-12-08

## Scope and worktree state

The checked-out branch is `codex/school-parent-portal`. No application code was changed for this report. The worktree was already dirty before validation:

- Modified: `backend/config/settings/base.py`, `backend/config/urls.py`, `backend/packs/school/permissions.py`, `frontend/package.json`, `frontend/package-lock.json`
- Untracked: `backend/packs/school/homework/`, `backend/packs/school/notices/`, `backend/packs/school/portal/`, and most of `frontend/apps/portal/`

These pending changes are portal-related and were left untouched. Results below reflect this dirty worktree, not only committed branch content.

## Branch stacking

The branch history is linear and contains all listed earlier feature commits in this order:

1. `codex/scaffold` at `54fd92d`
2. `codex/kernel-foundation` at `f65f225`, based on scaffold
3. `codex/people-files-i18n` at `b12d3e0`, based on kernel foundation
4. `codex/shared-finance` at `f3bf131`, based on people/files/i18n
5. `codex/shared-operations` at `1129d4b`, based on shared finance (with workflow, notifications, and reports commits in between)
6. `codex/school-sis` at `9925717`, based on shared operations
7. `codex/school-attendance-fees` at `09781cb`, based on school SIS
8. `codex/school-exams` at `7dd1993`, based on attendance and fees
9. `codex/school-parent-portal` at `7dd1993`, based on school exams

`git merge-base` confirmed each adjacent branch pair shares the prior branch head as its merge base. Important caveat: `codex/school-parent-portal` and `codex/school-exams` currently point to the same commit. The portal-related files in the worktree are not committed on the parent-portal branch.

## Local setup and check results

| Check | Result |
| --- | --- |
| `docker compose up --build --wait` | Pass, exit code 0 |
| `GET http://localhost:8000/api/v1/health/` | Pass, `{"status":"ok"}` |
| Documented migrations and dev DB role provisioning | Pass, migrations reported no pending work; provisioning exited successfully |
| Backend `pytest` | Fail: 7 passed, 31 errors in 11.24s |
| Frontend `npm test` | Pass: 1 test passed |
| Backend `ruff check .` | Fail: 26 errors, 6 fixable with `--fix` |
| Backend `ruff format --check .` | Fail: 5 files would be reformatted |
| Backend `mypy backend` | Fail: 5 errors in 2 files |
| `lint-imports` | Pass: 230 files and 456 dependencies analyzed; 1 contract kept, 0 broken |
| Frontend `npm run lint` | Pass |
| Frontend `npm run build` | Pass; Rollup emitted two non-fatal warnings about comments in installed Zod source |
| OpenAPI `spectacular --validate --fail-on-warn` | Fail: 3 warnings (1 unique), 0 schema errors |
| Documented Celery ping task | Pass; returned task id `7c619e38-3a18-4f71-8394-4bab75b232b4` |

### Failure excerpts

The backend tests fail while creating the test schema. The same missing relation was reported across the 31 setup errors:

```text
sql = 'ALTER TABLE "school_notices_notice" ADD CONSTRAINT ... FOREIGN KEY ("tenant_id")
REFERENCES "tenancy_tenant" ("id") ...'
django.db.utils.ProgrammingError: relation "tenancy_tenant" does not exist
======================== 7 passed, 31 errors in 11.24s ========================
```

The dirty worktree adds `notices`, `homework`, and `portal` model apps, but there are no migration directories under those apps. This is the immediate migration/test-schema risk to resolve before relying on the suite.

Ruff reported 26 errors in the new homework, notices, and portal files: unsorted imports and overlong lines. The formatter check flagged portal `models.py`, `selectors.py`, `services.py`, `urls.py`, and `views.py`.

Mypy reported:

```text
backend/packs/school/portal/selectors.py:98: error: Argument 1 to "list" has incompatible type "QuerySet[Notice, TypedDict({'id': UUID, 'title': str, 'body': str, 'published_on': date})]"; expected "Iterable[dict[str, Any]]"  [arg-type]
backend/packs/school/portal/selectors.py:99: error: Argument 1 to "list" has incompatible type "QuerySet[ExamSubject, TypedDict({'subject__name': str, 'exam_date': date, 'starts_at': time})]"; expected "Iterable[dict[str, Any]]"  [arg-type]
backend/packs/school/portal/views.py:163: error: Argument 1 to "NoticeOutput" has incompatible type "QuerySet[Notice, Notice]"; expected "dict[str, Any] | None"  [arg-type]
backend/packs/school/portal/views.py:179: error: Argument 1 to "HomeworkOutput" has incompatible type "QuerySet[Homework, Homework]"; expected "dict[str, Any] | None"  [arg-type]
backend/packs/school/portal/views.py:212: error: Argument 1 to "TeacherOutput" has incompatible type "QuerySet[Membership, Membership]"; expected "dict[str, Any] | None"  [arg-type]
```

OpenAPI schema generation reports the portal and notification APIs both define a serializer named `MessageInput`. The warning is duplicate component identity; generation had 0 errors but fails under `--fail-on-warn`.

## Implemented modules

### Kernel

- Tenancy: tenant context middleware, tenant-scoped manager, tenant base model, PostgreSQL row-level-security migrations, branch/settings/feature-flag models.
- Accounts and RBAC: tenant membership, authentication/session flows, one-time codes, role assignment, permission registry and default-deny API permissions.
- Audit: save-signal-based create/update/void events and an audit read endpoint.
- People: people/contact/relation records, Nepal province/district reference data, identifiers and scoped selectors.
- Files: file metadata, S3-compatible storage, upload/download endpoints, and PDF support.
- i18n: BS/AD calendar conversion, Nepali digits, `Money` using integer paisa, and Nepali/English number words.

`Tenant`, `User`, `Province`, and `District` are not tenant-base models. Tenant and user are root identity records; geography is global reference data. These are sensible exceptions but the blanket model rule in AGENTS.md does not document them.

### Shared

- Finance: integer-paisa ledger, invoices, payments, allocations, refunds, discounts, configurable tax rules, late fees, and finance documents. A deferred database trigger and service validation enforce balanced journal entries; ledger rows are append-only.
- HR: employee records, leave, attendance, payroll rules, payslips, and ledger posting.
- Notify: queued messages, templates, SMS credits, delivery attempts, and preferences.
- Workflow: configurable definitions, approval instances, steps, and inbox.
- Reports: registered datasets and export records.
- Inventory: only an app config and README; no inventory implementation found.

### School

- Academics: years, programs/classes/sections, subjects, class subjects, houses, and teacher assignments.
- Admissions and students: inquiries, applications, admission decisions, profiles, enrollments, guardian links, student documents, import, promotion, and transfer certificates.
- Attendance: attendance records, leave, and a fake device adapter.
- Fees: configurable fee structures and assignments, fee runs/bills, checkout, and collections linked to shared finance.
- Exams: configurable grading and result policies, exams, assessment components, marks, results/ranks, marksheet templates, exports, and background tasks.
- Portal-related work in the dirty tree: notice/homework models, family and teacher APIs, messaging and push endpoints. It is not committed to this branch, has no migrations, and the frontend portal workspace still has only a service worker and the README stating that the PWA is reserved for a later phase.
- Hospital: README only, consistent with the stated scope.

## AGENTS.md gaps and risks

- **Uncommitted portal feature and migrations:** the current branch does not contain a parent-portal commit. The uncommitted portal-related apps are installed but lack migrations and RLS policies; tests fail during database setup.
- **Feature flags are not wired:** `FeatureFlag` exists in tenancy, but searches found no feature-gate checks elsewhere in the backend. Optional modules are not demonstrably enabled/disabled per tenant.
- **Endpoint permissions:** application views inspected declare permission classes, with dynamic permission codes for method-specific endpoints. Health/public auth and schema/docs endpoints are explicitly public. No application endpoint missing a permission class was found in the scan.
- **UI localization:** checked admin screens use i18next for user-facing labels. The portal UI is not implemented yet, so it cannot be evaluated for localization.
- **Adapters remain placeholders:** real eSewa, Khalti, and ConnectIPS payment gateway operations are unconfigured; Sparrow SMS delivery is unconfigured; push delivery is not implemented. Fake adapters are present for development/tests.
- **Scope gap:** shared inventory is an empty scaffold.
- **Verification gap:** because test schema creation fails, current runs do not establish that the full suite or tenant-isolation cases pass.

No float or `DecimalField` usage was found in backend Python source. Existing business models generally inherit the tenant base model and audit signals cover its save events. The finance database balance trigger and service-level validation are present.

## Recommended fix order

1. Decide whether to preserve the dirty portal work or return to a clean parent-portal branch. Do not treat the current branch name as evidence that portal work is committed.
2. If keeping portal work, add migrations and RLS policies for each new model app, then rerun the backend test suite and resolve the test-schema errors.
3. Fix Ruff and mypy findings in the portal files, then resolve the duplicate OpenAPI serializer name and rerun schema validation.
4. Add actual per-tenant feature-flag enforcement and define/document any global-model exceptions to the base-model rule.
5. Keep inventory and real provider integrations explicitly out of pilot scope until implemented and tested with confirmed business/provider requirements.
