# ADR 0010: ShikshaOS S1 finance behavior

## Status

Proposed for the pilot branch.

## Decisions

- Monthly school billing uses the first day of each Bikram Sambat month. Only active-year fee structures and fee lines configured as monthly are included. One-time lines remain excluded.
- The accountant configures the number of days after the BS month begins for the due date. No default grace period or Nepal-specific fee rule is inferred.
- EMI schedules contain three accountant-entered AD due dates and split the overdue paisa balance as evenly as integer paisa permits. Any remainder paisa is assigned to the earliest installments. The accountant configures grace and reminder days.
- Journal entries dated on or before the tenant's fiscal lock are rejected by both finance services and a PostgreSQL trigger. Corrections use reversal entries in an open period.
- CSV exports contain NPR amounts derived from integer paisa. Tally XML uses finance account names as ledger names; a pilot accountant must verify import behavior with the school's Tally version before relying on it.

## Not included yet

- Provider callback handling and production eSewa, Khalti, ConnectIPS, and Fonepay flows remain unimplemented until the school supplies official test credentials and provider signing/API documents. The webhook delivery model is only groundwork, not a live callback endpoint.
- Transport and hostel charges are not automatically billed; their school modules and charge-item integrations are not present in this S1 slice.
- Pilot verification of Tally imports remains follow-up work. Provider signature windows, replay policy, callback payload fields, and reconciliation behavior also need provider documentation and review.
