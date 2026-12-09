# ADR 0026 · Scheduled fee emails

Fee email is opt-in per school through the `school-fee-email` feature flag. Create an English or Nepali email template and set the tenant setting `school-fee-email` to an object such as:

```json
{"template":"fee-due","language":"en","cutoff":"09:30","stop":"17:00","days":[-2,0,3]}
```

The existing school notification task queues messages inside the configured Nepal-time window. Offsets are calendar days relative to the due date. Negative values send before the due date, zero sends on the due date, and positive values send after it. The setting supports up to 12 offsets from 30 days before to 60 days after. Templates can use `$student`, `$date` (ISO AD), and `$amount` (integer paisa).

The service checks that the bill is unpaid, the primary guardian has an active school account and recorded email, and their email preference permits reminders. The delivery worker checks the preference again. The invoice, guardian and scheduled date form the idempotency key. Email uses the configured Django backend and existing delivery attempt tracking. Legacy SMS scheduling continues through its existing policy.
