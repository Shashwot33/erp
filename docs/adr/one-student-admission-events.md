# Admission event and family Today workspace

Student registration publishes `student.admitted` version 1 in the enrollment transaction. The outbox stores the original enrollment UUID. The worker resolves school policy through tenant-scoped selectors. The subscriber is enabled with the `school-student-onboarding` tenant flag.

The subscriber reuses configured school mailboxes, prepares a wallet and a first card when the wallet module is configured, assigns the fee structure for the original class and year, and queues an in-app welcome when the school provides an active `guardian-welcome` template. Existing manual fee overrides and blocked cards are preserved. The existing enrollment supplies class homework. Mailbox provisioning retains the existing fake and real adapter boundary.

The family Today workspace shows the selected child's daily attendance, gate arrival when enabled, and homework due today. It also displays updates from the signed-in account's existing private inbox.

Staff with student management access can see whether the admission event is pending, retrying, or processed. When transport is enabled, the tenant setting `school-transport-admission-stops` maps saved address districts, municipalities and wards to bus codes and stops. Each row has `district_id` (integer), `municipality`, `ward` (integer), `bus_code` and `stop`. One unambiguous match creates a proposal visible to transport managers. The existing staff assignment workflow confirms the final bus and stop.
