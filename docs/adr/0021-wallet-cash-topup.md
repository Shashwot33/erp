# ADR 0021 · Cash wallet top-ups

The wallet is enabled per school. A student wallet uses a fixed rate in whole paisa per token, copied from the tenant setting when the wallet opens. The default rate is 100 paisa. The school's configured cash asset receives a debit and the wallet liability receives a matching credit.

The service locks the student for wallet creation and the wallet for updates. It posts the journal, appends the wallet transaction and updates the cached balance in the same database transaction. A replay returns the original receipt and its original balance. A reused key with a different amount is rejected.

The family portal shows the linked student's balance and 50 most recent cash top-ups. The cash top-up API requires the separate wallet top-up grant, available by default to Owner and Accountant.

Enable the tenant feature flag `wallet` and set tenant setting `school-wallet` to an object with `cash_account`, `liability_account` and optional `paisa_per_token`. The account values are codes of existing active ledger accounts. Refresh system role grants with `python backend/manage.py seed_roles <tenant-slug>`. Post to `/api/v1/school/students/<student-id>/wallet/cash-topups/` with whole `tokens` and a UUID `idempotency_key`.
