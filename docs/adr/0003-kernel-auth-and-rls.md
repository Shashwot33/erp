# 0003. Global credentials and tenant-owned authorization

**Status:** Accepted

Use a global UUID user for shared email and phone credentials. Tenant memberships, grants, sessions, and challenges carry a tenant foreign key. Knowing an identifier or holding a token from another tenant does not grant membership. Tenant resolution uses a registered hostname, a subdomain of the configured base domain, or the development header. The header is disabled in production.

Django scopes writes and reads through the tenant context. PostgreSQL forces row-level security on each tenant-owned kernel table. Its policies use a transaction-local tenant ID, which middleware clears at the end of the request. Grant the runtime login table access without table ownership, superuser status, or bypass RLS. Use separate migration credentials in production. Local Compose assumes a restricted role on application connections after applying migrations with the development login.

Short-lived access tokens identify a tenant session. Refresh requests rotate the stored token identifier under a row lock. Requests validate both the current membership and session. Password and TOTP configuration changes invalidate existing JWTs. Owner bootstrap is an interactive management command. The kernel stores neither an owner password nor a production SMS integration in source.

Audit signals record tenant business mutations in the same database transaction. Audit rows have PostgreSQL SELECT and INSERT policies only. Internal authentication records are excluded from generic capture. Services record security events explicitly and omit authentication secrets from all audit payloads.
