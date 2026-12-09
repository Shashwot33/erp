# Release blockers

The local demo uses synthetic records. Schools need to resolve the decisions below before activating the corresponding workflow.

| Area | Evidence or decision still needed |
| --- | --- |
| School identity and Google sync | Verified domain, approved test tenant and administrator, delegated authorization, confirmed OAuth scopes and approved mailbox deletion policy |
| Fee gateways and credit | Merchant sandbox credentials, callback signing specs and replay rules, school-approved credit cap and billing policy |
| Reminders | SMTP and SMS test credentials, approved templates and consent handling, provider bounce and retry behavior |
| Transport and CCTV | Signed GPS device payload, authorized camera feed and network allowlist, permissions for camera locations and operator access |
| Gate biometrics | School and legal approval, guardian notice, deletion and retention policy, model license, validation dataset and review thresholds |
| Attendance and payroll | Approved cutoff, leave and absence policy, payroll workflow and verified Nepal statutory rates |
| Exams, reports and ID cards | De-identified import, marksheet, fee receipt, printer specs and school-approved ID formats |
| Pilot operations | A production-like load fixture, staging restore target, operator sign-off, recovery times and monitoring ownership |

See [external inputs](blockers.md) and [human verification](needs-human-verification.md).
