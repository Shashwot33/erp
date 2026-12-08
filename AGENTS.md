# Project: Sansar ERP

Multi-tenant ERP platform for Nepal. First product: School. Second product (later): Hospital.
The platform must be reusable: a shared kernel plus domain packs.

## Stack (do not change without asking)
- Backend: Python 3.12, Django 5, Django REST Framework, PostgreSQL 16, Redis 7, Celery
- API docs: drf-spectacular (OpenAPI). Versioned under /api/v1/
- Frontend: React 18, TypeScript (strict), Vite, Tailwind CSS, shadcn/ui, TanStack Query and Table, React Hook Form, Zod, i18next
- Tests: pytest, pytest-django, factory_boy; Vitest and Playwright for frontend
- Quality: ruff, mypy, import-linter, pre-commit, GitHub Actions CI
- Dev environment: Docker Compose (postgres, redis, backend, worker, frontend, mailpit, minio)

## Repo layout
backend/
  config/                 Django settings (base, dev, prod), urls, celery
  kernel/                 tenancy, accounts, rbac, audit, people, settings, files, i18n
  shared/                 finance, hr, inventory, notify, workflow, reports
  packs/school/           school domain apps
  packs/hospital/         (empty for now, create only a README)
frontend/
  packages/ui             shared components
  apps/admin              main web app
  apps/portal             parent and student PWA
infra/                    docker, compose, ansible later
docs/                     ADRs, API notes, runbooks

## Architecture rules (hard)
1. Dependency direction: packs -> shared -> kernel. Kernel never imports shared or packs. Shared never imports packs. Enforce with import-linter in CI.
2. Business logic lives in `services.py` of each app. Views and serializers stay thin. Read queries go in `selectors.py`.
3. Every model inherits a base model with: id (UUID), tenant (FK), created_at, updated_at, created_by, updated_by, version, is_void. Never hard delete business data. Use void or reversal.
4. Tenancy: every query is tenant scoped. Use a TenantManager that filters by the current tenant from request context. Add PostgreSQL Row Level Security as a second defence. Write tests that prove tenant A cannot read tenant B data.
5. Money is stored as integer paisa (BigInteger). Never use float. Provide a Money helper and a number to words helper (Nepali and English).
6. Dates: store AD dates. Provide BS conversion utilities and show BS or AD by tenant setting. All APIs accept and return ISO AD dates, the UI converts.
7. All user facing strings go through i18n (English and Nepali). No hardcoded UI text.
8. Finance is double entry: journal_entry plus journal_line, debit must equal credit (DB constraint plus service validation). Invoices and payments post to the ledger through services only.
9. Permissions: every endpoint declares required permission codes. Default deny. Row level rule example: a teacher sees only own classes.
10. Audit: every create, update, void on business models writes an audit event (who, when, before, after, ip). Sensitive reads are logged.
11. Integrations (SMS, payment, biometric, storage) use an adapter interface with a fake adapter for tests and dev. Never call external services in tests.
12. Background work (SMS, PDF, bulk invoices) runs in Celery, tasks are idempotent.
13. Configuration over code: fee structures, grading schemes, marksheet templates, ID formats are data in the database, never hardcoded.
14. Feature flags per tenant (django-waffle or a simple table) for every optional module.

## Coding standards
- Type hints everywhere. mypy strict for kernel and shared.
- Each feature ships with tests: unit for services, API tests for endpoints, one tenant isolation test.
- Migrations must be reversible and safe (expand then contract).
- Small commits, conventional commit messages. One feature per branch.
- No secrets in code. Use environment variables, provide .env.example.
- Do not add dependencies without listing them and the reason in the PR description.
- Do not use em dashes in docs or comments. Keep comments short and useful.

## Definition of done
- ruff, mypy, import-linter, pytest all pass locally and in CI
- Migrations included and applied cleanly on a fresh database
- OpenAPI schema generated without warnings
- Short note added to docs/ if a decision was made (ADR format)
- A summary at the end: what was built, what was skipped, how to run it, open questions

## When unsure
Ask a question or leave a clearly marked TODO with a reason. Do not invent business rules for Nepal (tax, grading, legal). List assumptions in the PR description.
