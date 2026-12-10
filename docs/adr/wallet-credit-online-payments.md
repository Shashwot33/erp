# eSewa and Khalti payments for guardian credit invoices

Enable the `school-wallet-credit-online` tenant flag after configuring the merchant. Set `WALLET_CREDIT_GATEWAYS` to a JSON object keyed by tenant slug. Each entry needs the school's HTTPS app `origin`, and an `esewa` or `khalti` object with a `mode` of `sandbox` or `live`, the merchant `secret` and the UUID of a matching active `method_id` backed by a finance asset account. eSewa also needs its `product_code`. Keep secrets in deployment configuration. Sandbox mode is limited to debug settings.

The app opens the gateway and stores the invoice, payer, expected amount and provider order before sending the user away. The return route `/family/wallet/payment/<checkout UUID>` discards provider query parameters. Django confirms funds through the official status or lookup API using the stored order. A worker rechecks outstanding attempts even if the browser is closed. The eSewa form is signed with HMAC-SHA256. Khalti redirects only to its approved payment hosts.

Verified funds are allocated to the guardian's invoice using the finance service. Duplicate provider transaction IDs cannot post additional payments. When a counter payment has already reduced the invoice, the excess verified funds remain a guardian advance. Use the existing finance processes for subsequent provider refunds and merchant reconciliation.

Local tests use fake provider responses and mocked protocol requests. Merchant acceptance needs eSewa merchant onboarding, product code and secret, Khalti merchant onboarding and API secret, and the deployed HTTPS return route registered with both providers.
