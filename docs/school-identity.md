# School identity operations

In a local Compose workspace, apply migrations and run the worker and scheduler with `docker compose up -d --build --wait`. For a previously created tenant, run `docker compose exec -T backend python backend/manage.py seed_roles <tenant>` to add the identity manager grant to the system roles.

Open School, then School email. Set the domain, student and staff name patterns, and the departure grace period. Patterns accept `{first}`, `{last}` and `{student_id_suffix}`. Changes affect new addresses. The admission and student import paths use the existing tenant ID format. The Pilot Tools student import accepts optional guardian columns and still accepts the older header. Enter explicit guardian contact details on admission to link siblings safely.

In dev, the fake provider creates a local account record. Use the queue to retry a failure, reset a password, or restore the mailbox of someone with an active school record. Claim and print the initial password within 24 hours. The claim invalidates the stored encrypted copy. The mail account and ERP sign-in use separate credentials.

Record transfer, graduation or withdrawal on the student profile to schedule suspension. Set an approved policy before using these features with real records. Workspace activation and automatic deletion are listed in [blockers.md](blockers.md).
