# ADR 0016 · School mailbox provisioning

## Decision

Reuse the existing student admission number format stored per tenant. Provision a mailbox once per person through a durable queue created after school enrolment or staff record creation. Django saves the queue entry in the same transaction as the person record. Celery polls committed entries and locks each one before processing. A student departure queues suspension after the school-configured grace period. Administrators can reset a provisioned password or request restoration for an active person. Domain changes apply to future addresses.

Use the admission ID suffix for students and numeric counters for address collisions. Configure naming patterns and Nepali transliteration in School email. Single admission and student imports may attach known guardian contacts. Reuse a verified account membership within the tenant and require a separate invitation across tenants. The adapter flag and database-backed fake keep development independent of a mail provider. The fake stores a password hash and a password-change requirement.

An authorized admin can claim the initial password once during a 24-hour window. The claim clears its encrypted envelope. The admin screen can print the credential slip. Audit events omit the envelope, the password hash and the plaintext. The generated mailbox is a separate identity from the ERP account.

## Provider activation

TODO: Supply an authorized Workspace service account, domain-wide delegation for the Directory user scope, the delegated admin identity, the school's verified domain, and a Workspace test tenant. Confirm account conflict handling and suspension using the Directory API. [Google Directory API user creation](https://developers.google.com/workspace/admin/directory/reference/rest/v1/users/insert)

