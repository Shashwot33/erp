# ShikshaOS Build Queue

Order matters. Each item lists Goal, Build, Rules, Acceptance. "Fake adapter" means an in-memory or file based test double with the same interface.

## ShikshaOS One architecture acceptance gates

The second Architecture and Flow PDF defines the release sequence. Keep the Q-series items below as the implementation backlog and track product acceptance against these gates.

| Gate | Acceptance |
| --- | --- |
| P0 Consolidate | Build the full stack from a fresh checkout of the consolidated default branch and verify CI. |
| P1 Platform | Every required role opens its workspace by URL and can refresh it. The single app supports staff sign-in, family OTP, device separation and a generated versioned API client. |
| P2 Student journey | Create a student once. Verify ID, configured mailbox, wallet card, fee setup, classroom access, reviewed transport proposal, guardian welcome and the family Today workspace. |
| P3 Money | Reconcile a simulated month to the paisa across purchases, wallet, named invoice lines, payments and ledger. Verify credit, merchant callbacks, statements and reminder fallback. |
| P4 Classroom | A teacher assigns homework and the student submits it online or offline. Verify marking, teacher review, parent visibility and fast roll call. |
| P5 Presence and safety | Verify device ingest, arrival, attendance, tracked bus and approved camera access. Staff overrides are audited and biometric use requires recorded consent. |
| P6 Intelligence | Verify attendance, collection and learning metrics on seeded data. Verify explainable risk and teacher approval of AI drafts. |
| P7 Apps and launch | Produce signed mobile and desktop builds, complete load and security checks, and record four weeks of acceptance at a real pilot school. |

Track provider credentials, school-owned policies, signing access and the pilot in [blockers.md](blockers.md).

## Q00 Baseline and green checks
Goal: a trustworthy starting point.
Build: run every check from AGENTS.md rule 3 on codex/shikshaos-assistant. Fix every failing test, lint, type and OpenAPI warning without changing behavior. Confirm Accountant, Teacher, Parent, Principal, Coordinator, Nurse, Gate Operator and Canteen Vendor roles actually receive grants through role_defaults registered by each app. Add a test that fails if any registered permission code is granted to no role, and a test that every endpoint has a permission class. Write docs/status-report.md with real counts.
Acceptance: all checks pass; report written.

## Q01 Dev role switcher (login disabled for now)
Goal: open the app, pick a role from a dropdown, land in that role's interface.
Build:
- Backend: POST /api/v1/dev/role-login/ with {role}. Only active under AGENTS.md rule 11. Returns a normal access and refresh token for a seeded demo user of that role in the demo tenant, skipping password and TOTP for that call only.
- Management command seed_demo_roles: creates a demo tenant (name "Demo School") and one user per role: super_admin, admin (owner), principal, coordinator, accountant, teacher, student, parent (linked to the demo student), nurse, gate_operator, canteen_vendor, receptionist. Link demo parent to demo student, demo teacher to a class.
- Frontend (admin and portal): replace the sign in screen with a card containing a Role dropdown (labels in English and Nepali) and a Continue button. Remember the last choice. Show a red DEV MODE banner on every page. Add a "Switch role" control in the top bar that returns to the dropdown. Role based landing: super_admin to platform console, admin and principal to dashboard, teacher to my classes, student and parent to the family portal, accountant to finance, canteen_vendor to POS.
- Keep the real login code and screens intact behind a flag so it can be switched back with DEV_ROLE_SWITCH=0.
Rules: AGENTS.md rule 11 exactly. Production settings refuse to boot with the switcher enabled.
Acceptance: tests that the endpoint returns 404 or 403 when DEBUG is false, when host is not allowed, and when the flag is off; prod settings raise on startup if flag is on; a teacher token from the switcher cannot read finance; Playwright test picks each role and sees the right landing page.

## Q02 Student and staff lifecycle automation (ID, school email, accounts)
Goal: add a student once and everything is created automatically.
Build:
- On student admission or CSV import: generate unique student ID using the configurable ID service; create user account; create or link guardian accounts (siblings by guardian phone or email); queue school email creation.
- School email: EmailProvisioner adapter interface (create, suspend, restore, reset password, delete after retention). Fake adapter, plus GoogleWorkspaceProvisioner class that uses the Google Admin SDK Directory API (users.insert, users.update suspended flag) behind a feature flag; keep real calls as clearly marked TODO with the exact needs in docs/blockers.md (a verified domain such as a school .edu.np domain, Google Workspace for Education tenant, service account with domain wide delegation, admin to impersonate). Do not invent API details beyond the public Directory API concepts.
- Naming rule is tenant configurable with a default of {first}.{last}{student_id_suffix}@{school_domain}; handle duplicates, Nepali names (transliteration setting), length limits, forbidden characters. The mailbox address is stored on the person record and shown in profiles.
- Initial password: random, forced change at first login, delivered to the guardian by SMS or printed credential slip, never stored in plain text or logged.
- Lifecycle: transfer or graduation suspends the account after a configurable grace period and deletes after the retention period; staff join and leave work the same way with a teacher id and teacher email.
- Celery tasks, idempotent, retries with backoff, a status screen listing pending, created, failed accounts with a retry button, and audit events.
Acceptance: creating a student via API and CSV creates ID, user, guardian link, a queued then created fake mailbox with the right address; duplicate names get distinct addresses; rerun is idempotent; suspend on transfer works; credentials never appear in logs.

## Q03 Complete records: students, teachers, parents
Goal: every person has a complete, searchable record.
Build: student 360 profile (personal, guardians, academics, attendance, fees, wallet, health summary visible only to allowed roles, documents, ID card, email, timeline of events); teacher and staff profiles (qualifications, subjects, classes, contract, attendance, documents, payroll summary visible only to HR and admin); parent profile (children, contacts, preferences for SMS, email, WhatsApp, language, consent records, payment history). Global search across people with permission scoping, duplicate detection and merge with audit, document vault with types and expiry reminders, bulk import and export, change history view.
Acceptance: role tests (parent sees only own children, teacher sees only own classes, accountant sees finance but not health), search tests, merge keeps history, export respects permissions.

## Q04 Homework and classroom (Google Classroom style)
Goal: teachers post homework, students submit or hand in on paper, marks come automatically where possible.
Build:
- Classroom model per class, section and subject with a stream of posts, topics, attachments, comments, announcements.
- Assignments with title, instructions, attachments, due date and time, late policy (allowed, penalty percent, closed), max marks, rubric, visibility schedule, and types: file or text submission, quiz (auto graded), and "on paper" assignments.
- Submission modes: online (files or text), and "handed in class" where the teacher marks a student as handed in with one tap on the roster; a handed in student is treated exactly like an online submitter with no penalty. Late logic uses the recorded submission time or the teacher mark time.
- Auto marking: multiple choice, true or false, numeric answers with tolerance, fill in the blank with accepted answers list; short text with keyword and synonym lists scored by rule; optional AI draft grading through the AI adapter that only suggests a mark and comment for teacher approval. Subjective work goes to a teacher grading queue with rubric scoring, inline comments and bulk "return to students".
- Student view: to do, done, late, graded tabs; reminders before deadline through notify; parents see read only status and marks.
- Gradebook: assignment marks aggregate into a gradebook and can optionally feed an exam AssessmentType (off by default).
- Plagiarism and duplicate submission flag by simple text similarity between submissions, shown to the teacher only as a signal.
- Offline friendly student submission queue in the PWA with retry.
Acceptance: tests for deadline and late penalty math, handed in versus online equivalence, auto grading of each type, teacher approval gate for AI marks, parent visibility rules, gradebook totals, file size and type limits.

## Q05 Token wallet core (cashless credit)
Goal: every student has a card and a token wallet.
Build:
- Wallet per student (and optionally staff), token ratio configurable (default 1 token = 1 rupee), append only WalletTransaction ledger (topup, purchase, refund, adjustment, credit_settlement) with idempotency key, source device or POS id, actor, and metadata. Balance is derived and cached with a reconciliation job that proves cache equals ledger sum.
- Card model: CardUID bound to a person with status (active, blocked, lost, replaced), scan endpoint that resolves a card UID or QR payload to a student safely (returns minimal info and photo for the cashier).
- Rules per student set by guardian or admin: daily spend limit, per transaction limit, blocked categories and items, credit limit (how far below zero the wallet may go), low balance and limit alerts.
- Top up by cash at the office, bank or gateway adapter (eSewa, Khalti fake adapters), with receipt; post to finance ledger through finance services (liability account for unspent tokens, revenue recognized on purchase according to configurable accounts; log accounting assumptions in docs/needs-human-verification.md).
- Parent app screens: balance, history with dates, items and quantities, set limits, top up, block card.
Acceptance: concurrent purchases can never break limits (select_for_update tests), replayed idempotency key returns the same result, ledger sum equals balance, credit limit enforced, lost card blocks purchases instantly, finance ledger stays balanced.

## Q06 Canteen and stationery shop POS
Goal: cashless purchases at canteen and stationery counter with itemized records.
Build: shop model (canteen, stationery, others), product catalog with categories, price, stock, barcode, active hours, allergen tags; POS web app for CANTEEN_VENDOR and shop staff: scan card (USB RFID reader acts as keyboard, camera QR), see student photo, balance and restrictions, add items by tap or barcode, confirm, print or show receipt. Each purchase creates a Purchase with lines (item, quantity, unit price, line total, date and time, shop, cashier) and a linked WalletTransaction. Refund and void with reason and approval, stock decrement with low stock alerts, daily closing report, vendor settlement report, offline mode that queues purchases locally with idempotency keys and syncs later (rejecting any that would break limits, with a clear reconciliation screen). Allergy warning if the student's health record lists an allergy matching an item allergen tag (shows to cashier only the warning, not the medical detail).
Acceptance: itemized purchase tests, restricted item blocked, stock updates, offline sync idempotent, void restores tokens and stock, settlement totals match ledger.

## Q07 Monthly invoice with itemized wallet usage
Goal: every month's bill shows exactly what the student bought.
Build: month end job (BS month aware) that, for each student with credit used or configured post paid items, creates invoice lines from Purchases not yet billed: date, shop, item, quantity, unit price, line total, grouped by shop with subtotals, then marks purchases as billed (idempotent per student and BS month). Prepaid token spend is shown as an information section (not billed again). Invoice PDF in English and Nepali with the itemized table; parent portal and email versions; dispute flow (guardian flags a line, accountant resolves with a reversal through finance). Credit settlement: payments allocate first to oldest credit then fees, or per tenant rule. Statement endpoint and CSV export per student.
Acceptance: month boundary tests, idempotent reruns, dispute reversal balances ledger, PDF contains dates and quantities, totals equal sum of lines.

## Q08 ID card production
Goal: print school ID cards for students and staff in bulk.
Build: card template designer (front and back, logo, colors, fields, photo placement, QR code and Code128 barcode, optional RFID UID field) saved as data; per role templates (student, teacher, staff); photo upload with crop and size validation; batch generation of print ready PDFs in CR80 size (85.6 x 54 mm) with bleed and crop marks, multiple cards per A4 sheet option, and single card export; print queue with statuses (pending, printed, delivered, reissued); bind a physical RFID card UID to a person by scanning; lost card flow (block old card in the wallet and gate, issue replacement, fee optional); card validity dates; public verification page for the QR (shows name, photo, class and validity only).
Acceptance: PDF dimension tests, QR resolves to verification page, lost card blocks wallet and gate scans, bulk batch of 500 cards generated in a Celery task, template data validated.

## Q09 Fee reminders and communication (email and SMS)
Goal: automatic reminders that parents actually receive.
Build: reminder policy per tenant (days before due, on due, days after, escalation steps, quiet hours, max per week), channels email (SMTP adapter, Mailpit in dev), SMS (existing adapter), WhatsApp and Viber adapters with fakes and TODOs, guardian channel preference and fallback order, templates in English and Nepali with variables (student, amount, due date, payment link, itemized summary), unsubscribe for non critical, delivery log with status, bounce handling, per tenant message credits and usage reports, bulk notices and emergency broadcast, scheduled and recurring messages, and an admin screen showing who was reminded and what happened. All sends idempotent per guardian, invoice and step.
Acceptance: policy scheduling tests, quiet hours respected, fallback order works with fake failures, no duplicate sends, unsubscribe honored for non critical only.

## Q10 Bus tracker
Goal: live bus location for parents, admin and drivers.
Build: vehicles, drivers, routes, stops, student to stop assignment, trips; GPS ingest endpoint (device payload with imei, lat, lng, speed, ignition, odometer, timestamp, validated and signed per device), Redis latest positions, location history partitioned by month, live map (Leaflet with OpenStreetMap) with SSE or WebSocket updates, ETA to stops using distance and recent average speed (documented as simple), parent notifications (bus started, 5 minutes away once per stop per trip, arrived at school, student boarded or exited when card scanned on bus), overspeed and route deviation alerts, driver web page (start trip, mark boarding), trip history and reports, geofence for school and stops, GPS simulator command for demos, device offline detection.
Acceptance: ingest validation and signature tests, ETA math tests, alert fires once, parent can only see their child's bus, simulator drives a full trip.

## Q11 CCTV integration
Goal: authorized staff view cameras inside the ShikshaOS interface.
Build: camera registry (name, location, type, RTSP or ONVIF URL, credentials encrypted), a stream gateway service in docker compose using MediaMTX or go2rtc that converts RTSP to HLS or WebRTC for the browser, short lived signed playback tokens issued by the API, role restricted grid and single camera views (principal, security, gate operator, admin; never teachers, parents or students unless explicitly granted), audit event for every view session, camera health monitoring and offline alerts, snapshot capture, event clips linked to alerts (stranger, fight alert placeholders are NOT built), retention settings, and a privacy notice setting. Do not store or proxy credentials in the browser. Provide a fake RTSP test source script for development using a looping video.
Acceptance: unauthorized roles denied, playback token expires, credentials never returned by any endpoint, audit rows created, health status updates.

## Q12 Facial recognition and gate
Goal: students and staff recognized at gate cameras and CCTV, feeding attendance.
Build:
- First write docs/adr/0015-face-recognition.md choosing an open source model (for example an ONNX ArcFace family model through InsightFace or a similar library), embeddings only (not images) stored encrypted, retention, deletion, thresholds and review policy, then continue without waiting.
- Consent model per person (guardian for minors), enrollment flow capturing several photos with quality checks, ability to withdraw and delete all biometric data.
- Recognition service (separate container or Celery worker) with an adapter interface and a fake adapter; endpoints for the gate kiosk page and for camera frame feeds from the Q11 stream gateway; similarity threshold configurable; top match plus confidence; liveness check as an optional pluggable step; low confidence goes to a manual confirmation screen; unrecognized faces create a Stranger Alert with snapshot for principal and security review; every match creates a RecognitionEvent with camera, time, person, confidence, reviewer.
- Fallback: RFID or QR scan at the same gate. Metrics: match rate, manual override rate, per camera stats.
Acceptance: consent required before enrollment, withdrawal deletes embeddings (test), threshold behavior tests with synthetic embeddings, stranger alert flow, no images leave the system, feature flag off by default.

## Q13 Auto attendance (students and teachers)
Goal: attendance fills itself from gate events, with humans correcting exceptions.
Build:
- Unified AttendanceEvent source (face, RFID, QR, bus boarding, manual, teacher roll call) feeding student attendance. Rules per tenant: first valid arrival before cutoff means present, after cutoff means late, no arrival by grace time means absent candidate. Roll call by the teacher stays the authority: it can confirm or override and every override is audited. Default present roll call UI with only exceptions to tap.
- Absent candidates trigger the grace period dispatcher (default 15 minutes) which checks approved leave and sends guardian messages through Q09 channels, idempotent per student per day.
- Teacher auto attendance: events from face, RFID, campus Wi-Fi IP or geofence check-in produce a daily teacher attendance record with first in, last out, late minutes against the timetable (build a minimal timetable model and import if one does not exist), absence detection, leave integration, and period level presence for substitute matching. IP and GPS are risk signals stored with evidence and a risk score for coordinator review, never proof. Output feeds payroll attendance input but never deducts automatically without an approved payroll run.
- Substitute matcher: free present teachers ranked by subject, grade and load with explanations, one click assignment and notifications.
- Dashboards: live arrival counts, late list, absent list, teacher presence board.
Acceptance: rule tests around cutoff and grace, leave suppression, override audit, idempotent dispatch, teacher lateness math, risk flag creates review item, payroll hook reads but does not auto deduct.

## Q14 Analytics: student, result and dropout
Goal: honest, explainable analysis for principals and teachers.
Build:
- Student record analysis: per student dashboard combining attendance trend, marks trend by subject, homework completion, fee status, wallet behavior summary (optional, aggregated), discipline and health flags (restricted), and strengths and weaknesses by chapter where data exists.
- Result analysis: class, section, subject and teacher level pass rates, grade distribution, average and median, comparison across terms and years, top and bottom performers, improvement and decline lists, question level item analysis when quiz data exists, export to PDF and Excel.
- Dropout and risk analysis: transparent rule based score (attendance below threshold, falling marks, repeated fee delays, many absences in a row, family or transport changes) with every reason shown. Add an optional trained model (scikit-learn logistic regression or gradient boosting) behind a feature flag, trained only on this tenant's historical data, with a documented evaluation (precision, recall on a holdout) and a clear rule that a score never triggers action by itself. Intervention log (who talked to the family, outcome) and follow up reminders.
- Dashboards with Recharts for principal (school wide), coordinator (class level), teacher (my students); cohort filters; visibility limited by role.
Acceptance: metric correctness tests on a seeded dataset, role visibility tests, risk reasons always listed, model evaluation script produces a report, no model score visible to parents or students.

## Q15 AI question maker
Goal: teachers generate good question papers quickly.
Build: question bank (chapter, topic, Bloom level, difficulty, marks, type, language English or Nepali, answer, explanation, source, usage history), Excel import and export, blueprint driven paper generation (marks by chapter, difficulty and type, avoid repeats from the last N papers, weights for chapter coverage and past frequency), manual swap, answer key, PDF and DOCX export with school header, and reuse of questions in homework quizzes (Q04). AI generation through the AI adapter (fake provider plus a stub for Gemini or OpenAI with TODOs): generate drafts from chapter text a teacher provides, never from student data; all AI questions start as DRAFT with a reviewer workflow and are never shown to students until approved; duplicate and near duplicate detection; difficulty calibration from real student results over time.
Acceptance: blueprint math tests, no repeat rule, approval gate, duplicate detection, export files open correctly.

## Q16 Role based experience and design polish
Goal: each role feels like its own app.
Build: role aware navigation and landing dashboards (super admin console, admin, principal, coordinator, accountant, teacher, student, parent, nurse, gate operator, canteen vendor), navy sidebar, light and dark mode, semantic colors, tabular numbers, NPR Indian grouping, BS and AD together, consistent empty, loading and error states, keyboard friendly tables, accessibility basics (labels, contrast, focus), Nepali and English complete, parent and student PWA install and offline shell. Write docs/ux-audit.md listing the top 20 workflows with click counts (target three or fewer).
Acceptance: Playwright smoke test per role in dev role switcher mode, no hardcoded strings (lint rule or test), screenshots saved to docs/ux-screens.

## Q17 Hardening for everything added
Goal: make the new modules pilot safe.
Build: permission sweep tests for every new endpoint, RLS and tenant isolation tests for every new table, N+1 query checks on the top endpoints, load test scripts for POS purchase, attendance events, GPS ingest and homework submit (k6 in infra/load) with honest results in docs/performance.md, backup and restore drill including new tables and encrypted biometric data, threat model for wallet, face, CCTV, email provisioning and dev role switcher (docs/threat-model.md), dependency and image scans in CI, update runbook and pilot checklist, compile docs/release-blockers.md from needs-human-verification.md and blockers.md.
Acceptance: all checks pass; release-blockers lists every human decision still open.

## Q18 Optional Google Classroom and Workspace sync
Goal: use Google tools where the school already does.
Build: adapter interfaces and fakes only (real calls as TODO): create or sync Google Classroom courses and rosters from ShikshaOS classes, import coursework grades into the gradebook, Google Calendar for exams and events. Documented limits and required OAuth scopes in docs/blockers.md.
Acceptance: adapter tests with fakes, feature flag off by default.


## Autonomous School requirements carried forward

- Q00 carries forward direct PostgreSQL isolation checks on notices, homework and portal tables.
- Q01 keeps the earlier demo fixture with 30 students, timetable, fees, exams and homework.
- Q02 includes audited provision and suspension, configurable admission numbering, Nepali transliteration, and a claim-once credential flow. Q08 owns card issuance and printing.
- Q04 retains the native Classroom approach, timed quizzes and a future import/export adapter.
- Q05–Q07 retain prepaid and credit modes, vendor settlement, a dry-run billing report, and reversal-only corrections.
- Q10 adds vehicle fuel logs, odometer and explainable anomaly review. Q11–Q13 retain consent revocation, manual review, campus check-in evidence and substitute ranking.
- Q15 retains the encrypted exam vault, scheduled release and recent principal TOTP approval. OMR can follow after sample review.
- Q17 carries forward provider callback signature and replay checks, fiscal date locks, and the earlier pilot runbook. Optional tenant configuration, export, clinic and school operations follow Q18.
