# ShikshaOS build log

## Q00 Baseline · DONE

63 backend tests and six browser tests passed, including database isolation, registered permission coverage, and seed checks.
No provider or business behavior changes. Nurse, Gate Operator and Canteen Vendor have no module grants until scoped endpoints exist.
No human input needed to reproduce local checks. See [status report](status-report.md).

## Q01 Dev role switcher · DONE

The localhost-gated endpoint, production startup refusal, 12 seeded demo roles, banner and role switching work. Local checks include 65 pytest cases and ten Playwright cases.
Existing staff and family routes open. Vendor now lands on the Canteen POS catalog. Gate and nurse land on their profiles while their modules are pending. No external credentials are needed for demo sign-in.

## Q02 School identity · BLOCKED on live Workspace and deletion policy

Student API and CSV enrollment, guardian reuse, Nepali aliases, fake provisioning, printed claim-once credentials, reset and grace-based suspension are integrated. 68 backend and ten browser tests passed locally.
The Google adapter still fails closed. Automatic deletion is deferred. Generated mailbox credentials do not sign users into the ERP.
Supply a verified Workspace domain, delegated credentials and the school-approved retention and deletion policy. See [school identity operations](school-identity.md).

## Q03 School records · IN PROGRESS

The student profile now shows active enrollment, monthly attendance, published results, authorized fee balance and audit history. The API denies unrelated teacher, guardian and cross-tenant access. The local checkpoint passed 69 backend tests, 11 browser tests, and both builds.

Added permission-scoped search across students, guardians and staff, sibling lists, active staff contracts, and audited CSV export. Added scanned PDF attachment, document type and expiry, an expiry watch, and opt-in daily in-app reminders. The duplicate review lists exact shared phone numbers and case-insensitive email matches without changing person records. Verified locally with 71 backend tests, 12 Playwright tests, and both builds. See [school records](school-records.md).

Added reversible directory grouping with a primary record, explicit confirmation, undo, tenant RLS, and audited links. Original profiles, exports, relationships and sign-in access are preserved. Verified 72 backend tests and 12 Playwright tests. See [ADR 0017](adr/0017-directory-record-grouping.md).

Added account-level SMS and email preferences in the family portal and audited staff qualifications in the directory. Verified locally with 74 backend tests, 13 Playwright tests, and both builds. See [school records](school-records.md).

Added an audited link from staff records to active school accounts. The staff directory shows the linked account's subjects, classes, sections and academic years. The local demo teacher shows two assigned sections. Verified 75 backend tests, 13 browser tests and both builds. See [ADR 0018](adr/0018-staff-account-link.md).

Added audited staff attendance and finalized payroll summaries with independent grants. Verified 76 backend tests, 13 browser tests, both builds and a local staff directory smoke check. See [ADR 0019](adr/0019-staff-directory-hr-summary.md).

Resume with staff documents and additional guardian preferences and consents. Reconciliation of underlying HR and financial records remains separate from directory grouping. Health, wallet and ID cards need their dependent modules.

## Q04 Homework and classroom · IN PROGRESS

Students can submit text to the homework for their current enrollment. Teachers can accept late work and review submissions for their assigned classes. Guardians see submission status. Verified 77 backend tests, 14 browser tests, both builds and the demo student form. See [ADR 0020](adr/0020-homework-submission.md).

Paper and file submissions, classroom streams, rubric and quiz grading, and a persistent offline submission queue remain open.

## Q05 Token wallet · IN PROGRESS

Implemented cash top-ups with idempotent receipts, row locking, matched finance journal entries, append-only wallet history and a family balance view. Verified 78 backend and 14 browser tests, both builds and a synthetic 100-token deposit in the local demo. See [ADR 0021](adr/0021-wallet-cash-topup.md).

Q06 adds office-issued wallet cards, blocking and prepaid spending. Guardian spending controls, credit limits, automated reconciliation and gateway top-ups remain open.

## Q06 Canteen POS · IN PROGRESS

Added tenant-scoped shops, vendor links, product prices and initial stock, and exact barcode lookup. The Canteen Vendor demo lands here and shows its assigned shop. Verified 79 backend tests, 15 Playwright tests, both builds and live demo barcode lookup. See [ADR 0022](adr/0022-canteen-pos-catalog.md).

Card checkout now records itemized purchases, adjusts stock and debits the prepaid wallet with a matching journal entry. Verified with 80 backend and 15 Playwright tests and a local demo sale. Refunds, offline reconciliation, vendor settlement and low-stock alerts remain open. See [ADR 0023](adr/0023-prepaid-pos-checkout.md).

## Q07 Monthly wallet usage · IN PROGRESS

The family wallet shows prepaid purchases itemized within the selected BS month. It supports an authorized CSV export and audits reads. Existing prepaid activity remains informational. Verified 81 backend tests, 15 browser tests, both builds and the live demo statement. See [ADR 0024](adr/0024-prepaid-wallet-statement.md).

Credit and postpaid invoice integration, reversals and dispute handling, and invoice PDF and email remain open.

## Q08 ID cards · IN PROGRESS

Added audited student ID printing as a single CR80 PDF and batch A4 sheets through the API. Verified PDF dimensions, the live demo download, and 15 browser tests. Configurable front and back templates, staff cards, consent-aware photos, print queue, larger batches and card verification remain open. See [ADR 0025](adr/0025-student-id-printing.md).

## Q09 Fee reminders · IN PROGRESS

Added opt-in fee emails for a tenant-configured schedule and Nepal-time queue window. The primary guardian's email preference is checked before queueing and again at delivery. Repeated worker ticks use the same invoice, guardian and date key. Verified 83 backend tests, 15 browser tests and both builds. See [ADR 0026](adr/0026-scheduled-fee-email.md).

Cross-channel fallback, weekly caps, provider-specific delivery handling and an admin reminder screen remain open.

## Q10 Bus tracker · IN PROGRESS

Added tenant-scoped buses, operators, rider assignments, trip start and finish, and authenticated coordinate reporting. The family portal shows only the assigned bus, flags stale positions and clears the display after the trip. Verified 84 backend tests, 16 Playwright tests, both builds, and the demo with one assigned and one unassigned child. See [ADR 0027](adr/0027-assigned-bus-position.md).

Signed GPS hardware ingestion, route and stop management, map and ETA, trip history, boarding notifications and simulator work remain open.

## Q11 CCTV · IN PROGRESS

Added a tenant-scoped camera inventory with encrypted RTSP connection settings, role-based access and audit events. Admin and Owner can register cameras, while Principal and Gate Operator can read the inventory. Verified 85 backend tests, 16 browser tests, both builds and the Gate Operator demo. See [ADR 0028](adr/0028-cctv-camera-registry.md).

Stream conversion, signed playback, camera health monitoring, snapshots and retention controls remain open.

## Q12 Gate and biometric consent · IN PROGRESS

Added an audited wallet-card gate desk with idempotent arrivals and departures, and a separate guardian consent and withdrawal control. Each feature is independently off by default. The local demo verified both paths. See [ADR 0015](adr/0015-face-recognition.md).

Face enrollment, encrypted embeddings, retention and deletion, and the camera recognition adapter remain open.

## Q13 Automatic attendance · IN PROGRESS

Added opt-in projection of first gate arrivals into present and late daily marks with a tenant cutoff. Approved leave and teacher marks take precedence. The roster labels gate-derived marks. Verified 87 backend tests, 16 browser tests, both builds and the demo teacher roster. See [ADR 0029](adr/0029-gate-attendance-projection.md).

Grace-period absence candidates, teacher attendance, substitute matching and attendance dashboards remain open.

## Q14 Student analytics · IN PROGRESS

Added a permission-scoped learning progress view with monthly daily attendance, published exam results and homework submission counts for the current enrollment. Verified 88 backend tests, 16 browser tests, both builds and the local student profile. See [ADR 0030](adr/0030-student-learning-progress.md).

Cohort and subject dashboards, risk reasons and intervention workflows, and report exports remain open.

## Q15 AI question maker · IN PROGRESS

Added a fake question-draft provider, scoped question bank, independent reviewer approval and approved-only PDF export with duplicate and total-mark checks. Verified 89 backend tests, 16 browser tests, both builds and the teacher draft, Admin review and PDF in the local demo. See [ADR 0031](adr/0031-reviewed-question-papers.md).

Blueprint-driven selection, question editing and taxonomy, import, DOCX and live AI provider integration remain open.

## Q16 Role experience and design · IN PROGRESS

Added persistent system, light and dark appearance selection in the administration and family portals. Verified 18 browser tests and both frontend builds. Documented navigation paths for 20 demo workflows in [UX audit](ux-audit.md). Wider accessibility review, full localization checks and reference screenshots remain open.

## Q17 Release hardening · IN PROGRESS

Added PostgreSQL policy checks for 15 feature tables and append-only policy and trigger checks for wallet transactions, purchases, purchase lines and gate scans. A local restore into a disposable database matched 92 applied migrations, two tenants and record counts across six feature tables. The restored gate table retained forced RLS. Verified 90 backend tests, 18 Playwright tests and both builds.

[Threat model](threat-model.md), [release blockers](release-blockers.md) and [performance scope](performance.md) document the current controls and remaining pilot validation. Staging restore, load benchmarks and the full query budget review remain open.

## Q18 Workspace sync · IN PROGRESS

Added a local fake adapter and audited Admin preview for Classroom course and roster synchronization and exam calendar events. The fake validates sample grades against the planned roster, rejects invalid scores and deduplicates coursework grades. Verified 91 backend tests, 18 browser tests, both builds and the demo with two courses, 30 roster entries and two exam events. See [ADR 0032](adr/0032-workspace-sync-preview.md).

Workspace authorization, durable provider mappings, gradebook writes, broader calendar events and live Google integration remain open.

## Resume and ordering

Use [BUILD_QUEUE.md](BUILD_QUEUE.md) as the ordered driver. It combines the Vision Build Pack with the applicable details from the Autonomous School plan. Earlier commits remain available. Demo implementation starts from `bb139e6` and school identity from checkpoint `09d314a`. Reapply each onto its matching queue branch before filling the remaining acceptance criteria. See [blockers.md](blockers.md) for external inputs.
