# 0008. Attendance slots and school fee runs

**Status:** Accepted

Daily attendance uses an empty period code. Other period codes create separate attendance slots for the same student and day. Teachers can mark the sections they are assigned to. A promotion cannot roll back after attendance has been entered against a new enrollment.

A tenant can set `school-absence-sms` and `school-fee-sms` to objects such as `{"cutoff":"10:30","template":"school-absence","language":"en"}`. Beat checks on a five-minute interval in the configured Nepal timezone. Absence messages use daily marks and the primary guardian. Fee reminders cover unpaid invoices due on or before the job date. Stable keys prevent duplicates across reruns on the same day.

A device adapter receives an event with `event_id`, `enrollment_id`, and an ISO Gregorian `day`. The fake adapter records a daily presence and deduplicates the event. Production device authentication and provider integrations are separate deployment work.

A fee run identifies one class structure and the tenant's billing period label. Its invoices use finance services, and a retry reuses completed work. Override prices, scholarship eligibility, and approved discount rules come from tenant data. The fake online gateway can open a local checkout and never confirms a real payment.
