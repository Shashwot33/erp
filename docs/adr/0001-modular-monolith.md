# 0001. Modular monolith

**Status:** Accepted

Sansar ERP needs a shared platform for education and future domain packs.

Run Django as a modular monolith with Celery worker and scheduler processes. Domain packs can import shared modules and the kernel. Shared modules can import the kernel. Import Linter enforces this direction in CI. Put writes and business rules in services, and read queries in selectors.

The modules can share database transactions and ship as one deployment. Changes to shared modules must preserve the behavior their consumers depend on.
