# Wallet credit approval

The school sets a per-student credit ceiling in whole tokens. An active primary guardian can approve an amount up to that ceiling. Both start at zero. The workflow is available to tenants with the wallet and `school-wallet-credit-approval` flags enabled.

A reduction in the school ceiling also reduces the recorded guardian amount. A subsequent increase needs fresh guardian approval for the higher amount. Replacing the primary guardian or voiding their membership makes the previous approval ineffective. The guardian link is recorded on the wallet, and wallet updates use row locks and the existing audit log. PostgreSQL enforces the school ceiling and the guardian reference for positive approvals.

The approval workflow records permission for future credit checkout. Creating a receivable, collecting it and adding it to the monthly invoice are pending.
