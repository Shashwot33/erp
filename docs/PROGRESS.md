# Autonomous School progress

The combined queue now tracks active progress in [BUILD_LOG.md](BUILD_LOG.md). This document preserves the earlier phase history.

## Phase status

| Phase | Work | Status |
| --- | --- | --- |
| 0 | Baseline stabilization | Done |
| 1 | Demo role switcher | Done |
| 2 | Automatic school identity | In progress |
| 3 | Records and ID cards | Not started |
| 4 | Cashless wallet | Not started |
| 5 | Attendance automation | Not started |
| 6 | Biometrics and CCTV | Not started |
| 7 | Transport | Not started |
| 8 | Homework and classroom | Not started |
| 9 | Fee automation | Not started |
| 10 | Student analytics | Not started |
| 11 | Question maker | Not started |
| 12 | UI and role navigation | Not started |
| 13 | Optional operations | Not started |

## Phase 0

The current assistant branch already includes the migrations, RLS policies, and schema fixes cited in the historical status report. Added restricted-role PostgreSQL isolation checks for all five tables in notices, homework, and portal, including denial with no tenant context. Ruff, mypy, Import Linter, migration drift, warning-free OpenAPI, 62 pytest cases, frontend lint, Vitest, both builds, and six Playwright cases passed locally.

## Phase 1

Added development-only demo sign-in from both apps, an idempotent 30-student demo seed, and distinct teacher and family navigation. Production startup refuses the flag and disabling it revokes demo session usage. Run the instructions in [demo-mode.md](demo-mode.md). Ruff, mypy, Import Linter, migrations, OpenAPI, 64 pytest cases, frontend lint, Vitest, both builds, and eight Playwright cases passed locally.

## Phase 2

Reuse the existing tenant-configurable student identifier. Build a tenant-scoped mailbox provisioning queue with a database-backed fake service, claim-once credentials, and suspension on school departure. Google Workspace activation depends on verified school credentials.

## Running and resuming

Run `docker compose up -d --build --wait` and use the backend container for Django checks. Run the frontend checks in `frontend`. Continue with the first incomplete phase on its own stacked branch.

## External inputs

Google Workspace service account, delegated permissions and verified school domain, SMS provider test credentials and documentation, payment provider signing documents and credentials, and authorized camera stream details are pending. Keep integrations local or fake while those inputs are unavailable.
