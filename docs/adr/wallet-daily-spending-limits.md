# Daily limits for prepaid school wallets

Enable `school-wallet-spending-limits` for a school that already uses wallets. Staff with wallet card management permission set the school cap. The linked primary guardian sets the guardian cap in the family workspace. Each party can update its own cap and view the effective cap. The smaller of the two configured limits applies. Blank removes that party's cap, while zero pauses purchases.

All amounts are whole tokens. Checkout adds the proposed charge to the total of posted wallet purchases on the school day in Asia/Kathmandu. The wallet lock serializes checkout and cap changes. A rejected purchase leaves stock, balance and ledger unchanged. A replay of a successful checkout returns its original result even after a limit changes. Top-ups do not reset spending for the day.

Existing wallets have blank caps. The feature flag starts off. This policy governs prepaid spending. Credit receivables, credit-limit approvals and month-end credit billing remain separate acceptance items.
