# Approved credit in shop checkout

Checkout uses prepaid tokens first. It can post a shortfall to the tenant's configured `credit_receivable_account` asset account when wallet credit approval and checkout are enabled. The wallet row lock serializes purchases, cap changes and top-ups. The daily cap includes the full purchase. Outstanding credit and the new shortfall must fit within the current, independently approved limit.

The append-only wallet transaction records the credit split and approving guardian link. The shop stores the split on each purchase line, in stable product ID order. The journal recognizes shop income once, debits the prepaid liability for prepaid tokens and debits the credit asset for the shortfall. Receipt replay returns the original split. Wallet top-ups remain prepaid funding, and outstanding credit remains a separate school receivable.

The family statement shows item, date, quantity, price and prepaid and credit amounts for credit-funded lines. Regular prepaid-only exports keep their existing columns. A month with credit adds the two split columns. The outstanding token total is available on the family wallet.

The `school-wallet-credit-checkout` flag defaults off. Keep it off for real schools until monthly invoice transfer and settlement are available and the school's credit policy is approved.
