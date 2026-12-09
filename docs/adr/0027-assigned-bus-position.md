# ADR 0027 · Assigned bus position

An enabled school can register a bus with an assigned operator, link a student to that bus and a named stop, and start or finish a trip. A school manager configures assignments. The authenticated position API accepts coordinates during an active trip from a manager or the bus's assigned operator with the reporting permission. The API rejects coordinates out of range and stale timestamps. Replaying the latest identical report succeeds without changing its position.

The family portal polls every 15 seconds while the Bus tracker tab is open. Families can see only the current position of their student's assigned bus. It labels positions older than two minutes. Finishing a trip clears the displayed coordinates. Position reads are audited. Coordinates stay within the authenticated portal.

Enable the `school-transport` tenant feature and refresh existing system roles with `python backend/manage.py seed_roles <tenant-slug>`. Manager and operator routes are under `/api/v1/school/transport/`. The family endpoint is `/api/v1/school/portal/children/<student-id>/bus/`. For a dedicated operator, grant `school.transport.report` on a tenant role and assign that membership to its bus.
