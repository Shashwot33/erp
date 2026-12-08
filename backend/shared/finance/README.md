# Shared finance

Configure the tenant's ledger and an explicit fiscal period before issuing documents.

```sh
docker compose exec backend python backend/manage.py init_finance pilot FY2026 2026-01-01 2026-12-31
docker compose exec backend python backend/manage.py seed_roles pilot
```

The sample dates are for local testing. Configure charge items, expense accounts, applicable tax rules, and fee rules for the actual tenant. The ledger services are shared by school and other packs. See [the finance ADR](../../../docs/adr/0005-shared-finance.md) for journal and tax assumptions.
