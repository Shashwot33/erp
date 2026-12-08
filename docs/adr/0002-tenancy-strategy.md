# 0002. Tenant isolation strategy

**Status:** Accepted

Use shared PostgreSQL tables keyed by tenant. The kernel phase will add tenant resolution, a context-scoped tenant manager, and PostgreSQL row-level security on tenant-owned data. Request and background job entry points must establish the tenant context before accessing those rows.

Use a database runtime role subject to row-level security. Test isolation using two tenants and verify that ordinary application queries and direct database queries cannot read another tenant's data. The scaffold creates no tenant records or tenant-owned tables.
