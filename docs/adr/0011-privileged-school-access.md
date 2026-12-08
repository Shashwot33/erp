# 0011. Privileged school access

**Status:** Accepted

Each tenant owns a set of system roles. Super Admin is a tenant administrator. The role has no cross-tenant access. Principal and Coordinator receive school operations permissions. A teacher keeps access through their assignments, and a parent through explicit guardian links. Existing tenants can rerun `seed_roles` to add system roles and built-in grants.

Super Admin, Principal, and Accountant are required to enroll and verify TOTP. The first password login returns an authenticator setup challenge without any access or refresh token. Completing the challenge issues a session. Existing sessions without a verified factor lose access when a user gains a mandatory role. A user with one of these roles cannot disable TOTP.

Sensitive finance API writes require TOTP verified in the last ten minutes, including when performed by an owner or administrator. Sign out and sign in to obtain a fresh verification. Users who can manage finance and have optional TOTP can set it up from the sign-in form. Refreshing a token preserves the original verification time.

Tenant admins use `/api/v1/tenant/profile/` for tax identifier, address, logo, and campus settings. Campus settings are configuration. No presence or identity decision uses them. The logo must be a clean image already uploaded in the current tenant. PostgreSQL blocks audit updates and deletes independently of Python and row-level grants.
