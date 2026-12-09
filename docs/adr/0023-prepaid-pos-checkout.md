# ADR 0023 · Prepaid POS checkout

A vendor uses a wallet card ID from the school office and adds products by barcode or from the shop catalog. The office issues or blocks a card from the student record after the wallet exists. An active student's wallet supports one active card. A blocked card cannot authorize a new checkout.

The server scopes checkout to the vendor's assigned shop. It takes current prices and stock from locked product rows. An itemized receipt, inventory decrement, wallet debit and balanced finance posting commit together. The wallet liability is debited and the configured shop income account is credited. Prices are integer paisa. A total must convert to whole tokens at the wallet's configured rate and stay within the prepaid balance.

Set the `shop_income_accounts` object in the `school-wallet` setting to map each shop code to an active income account code. Refresh the school role grants with `python backend/manage.py seed_roles <tenant-slug>`. The checkout request UUID is scoped to the shop. An identical retry returns the same receipt and a changed cart with the same UUID is rejected. Browser retries retain the key while the cart and card stay unchanged in the current session.

After purchases exist, retain the transaction kind column and purchase tables when rolling back application code. A schema rollback across this feature requires a data-preserving operational migration review.
