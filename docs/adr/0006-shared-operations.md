# 0006. Notifications, approvals, reports, and payroll

**Status:** Accepted

Notification templates use simple named substitutions. Messages are persisted before the queue callback, and the delivery task locks the message and SMS credit balance while making an attempt. SMS providers receive a stable idempotency key. Development uses fake SMS, while the Sparrow integration awaits verified specifications. Web Push transport is part of the portal phase. A provider that cannot deduplicate retries may deliver twice if a worker exits after the provider accepts the send.

Workflow definitions select a user or role per step. Instances snapshot that definition, place eligible approvals in the inbox, and start each step's SLA when activated. Requesters cannot approve their own requests. Role-based decisions recheck current membership and assignments. Finance discounts can require approval through the workflow adapter.

Dataset registrations define filters, columns, and permissions. Reports cap export size and neutralize spreadsheet formula prefixes in text cells. Openpyxl writes XLSX exports. Saved views belong to the requesting user.

Monthly payroll posts a balanced entry through finance. Tax and social security rates are effective-dated data and no official rates are seeded. An accountant must confirm the effective Nepal tax and SSF calculations before running pilot payroll.
