# Pilot validation

## PostgreSQL restore

Restored a local Docker Compose backup into the separate database `shikshaos_restore_pilot` on PostgreSQL 16. The restored database contained 65 migration records and one tenant, matching the development source. The scripted backup, restore and count comparison finished in 16 seconds in a separate repeat drill. Rehearse the restore and application smoke checks in the staging environment before launch.

## k6 benchmark

Ran both workflows concurrently for 10 seconds in Docker Desktop with PostgreSQL 16, Redis 7 and the Django development server. An isolated database held one synthetic tenant, invoice and enrollment. Each fee iteration allocated a payment and replayed the same idempotency key. Attendance iterations marked the same enrollment for the same period.

| Workflow | Requests | p95 |
| --- | ---: | ---: |
| Fee collection and replay | 102 | 206.11 ms |
| Attendance | 51 | 109.53 ms |

All 153 checks passed and no requests failed or iterations were dropped. The dataset and run duration were suited to a smoke benchmark. Measure sustained load with representative school data in staging.

The k6 script and fixture are in `infra/load`. Start a local development backend with a separate database named `shikshaos_load_*`, migrate and grant the runtime role there. Pass `seed.py` to `manage.py shell --no-imports` using the database owner and capture its JSON output as `PILOT_FIXTURE`. Use a fresh database for each fixture run and keep its token private. Set `PILOT_BASE_URL` to that backend and `PILOT_RUN` to a unique string, then run `k6 run infra/load/pilot.js` on the same network. Fee iterations write to the fixture ledger.
