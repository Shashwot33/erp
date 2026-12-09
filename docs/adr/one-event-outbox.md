# ShikshaOS One Phase A event outbox

## Context

The architecture PDF puts a shared event spine before the role-aware shell and the integrated school day. Gate attendance already has a working tenant-configured projector.

## Decision

Publish `gate.scanned` in the same transaction as the immutable gate scan. The event stores the gate scan UUID. Student identity and attendance policy are resolved through the existing tenant-scoped selectors. PostgreSQL RLS protects the event table.

Celery Beat schedules a bounded drain for each active tenant every minute. A database row lock serializes each delivery. The handler database changes and the completion marker commit together. Failed handlers roll back and become eligible for retry after five minutes. The current handler has only database effects. External integrations will need their own idempotency keys because a database rollback cannot undo an external call.

The attendance subscriber uses the scan's school day, existing enrollment eligibility rules, and the cutoff configured when the event is processed. It skips outbound scans. Existing teacher marks and approved leave retain precedence. The existing attendance schedule also reconciles current-day scans, including scans created before this migration.

## Operations

Inspect worker logs for the event UUID if delivery repeatedly fails. Once the problem is fixed, the scheduler retries pending events automatically. An operator can invoke `config.tasks.drain_outbox` with the affected tenant UUID after the retry window expires. Delivered events are skipped.

The first checkpoint covers the gate and attendance event. The rest of the event catalogue, wallet relocation, and later PDF phases remain open.
