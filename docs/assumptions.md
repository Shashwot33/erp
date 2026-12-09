# Autonomous School assumptions

## 2026-12-08

- The current assistant branch is the baseline. Retain the existing reversible migrations and add the missing regression coverage.
- Demo enrolments and example academic rules are synthetic. The demo grants access through role-specific, passwordless sessions confined to the reserved local tenant.

## 2026-12-09

- School email remains separate from ERP sign-in. Capture the initial password once in admin. Prefer the operator handoff path over SMS during the fake-provider stage.
