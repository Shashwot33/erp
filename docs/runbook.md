# ShikshaOS pilot runbook

## Start and onboard

1. Copy `.env.example` to `.env` for a new install, then run `docker compose up -d --build --wait`. The admin runs on port 5173 and the parent portal on 5174.
2. Set `ONBOARDING_CONTROL_TENANT` to the slug of the separately provisioned operations tenant. Give the onboarding operator its `super_admin` role and enroll their authenticator.
3. In Admin, open Pilot Tools and use Onboard School. Enter the owner and academic year details, choose enabled modules, and provide the school's approved fee heads and grading scheme. Review grading with the school before publishing results.
4. Sign in as the new owner on the school's tenant and set up classes, sections, cash or bank collection accounts, and the opening equity account before importing.

## Migrate school records

Download matching templates in Pilot Tools. The template API offers Excel with `?file_type=xlsx`. Keep student numbers and phone numbers as text, dates as ISO AD dates, and money as integer paisa. Import staff and students before guardian links and opening balances. Use the academic year and section UUIDs in the student template. Preview each file, correct the errors by row number, then apply. A failed batch rolls back in full. The limit is 2,000 rows and 5 MB per file.

Use a stable unique reference per opening balance. The importer debits receivables and credits the provided equity account. These balances are recorded in the ledger. Settle any invoice-level migration needs with the school's accountant before pilot billing begins.

## Backup and restore

Set `BACKUP_DATABASE_URL` for a dedicated account that can read all required rows, including under row-level security. Set `BACKUP_DIR` to a restricted volume writable by the Celery worker. The beat schedule runs nightly at 01:30 in the configured Celery time zone when the backup connection is set.

Run a backup manually with `docker compose exec -T backend python backend/manage.py backup_database`. Transfer validated archives to encrypted, access-controlled off-host storage and set retention according to school policy. Monitor the age of the latest off-host backup.

For a restore drill, create a new empty database with a different name. Set `RESTORE_DATABASE_URL` to that database and run `docker compose exec -T backend python backend/manage.py restore_database /backups/<archive>.dump`. Keep the restored environment isolated from messaging and payment integrations. Reapply runtime role grants, compare key row counts, check migrations, and verify tenant isolation, sign-in and the ledger. Record backup age, restore time and who verified the drill. To automate the backup, restore and count comparison, mount `infra/backup/restore-drill.sh` into the backend container and run it with `sh` and both connection URLs set. Keep the source stable while comparing counts.

## Monitoring

Use `/api/v1/health/` for readiness. Scrape `/metrics/` on a private network with a bearer token from `METRICS_TOKEN`. Import the Grafana dashboard in `infra/observability`. Set `SENTRY_DSN` only after reviewing the deployment's data-handling policy. Request logs include tenant and user UUIDs, route, status and latency. Restrict log access and retention. Apply TLS at the deployment proxy and restrict network access to PostgreSQL, Redis and the metrics endpoint.


## Deployment and rollback

Build and record immutable image revisions from the same commit. Verify CI, create and verify a backup, deploy staging, and apply migrations using the migration owner. Run the runtime API with its restricted database role. Before switching traffic, verify health, privileged sign-in, an attendance mark and fee receipt, and a guardian account. Start the worker and exactly one scheduler per environment after the database migration succeeds.

If a release fails, pause writes and background dispatch before returning traffic to the previous images. Roll back the schema only after testing the reverse migrations and reviewing data loss with the release owner. If a database restore is required, restore to an empty database, verify its contents and confirm the acceptable recovery point before switching connections.

## Incident response

Record the start time, affected tenants and release revision. Use health, Grafana and the structured request logs to identify the affected workflow. For a suspected payment issue, pause collection or callbacks and reconcile provider references against the immutable ledger. Reverse confirmed errors through the finance service. If access to student data is suspected, restrict the affected credential or route, retain audit evidence and follow the school incident process. Record the fix and verification before bringing traffic back.
