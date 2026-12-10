# Monthly wallet credit invoicing and settlement

The existing BS monthly billing job includes eligible wallet credit purchases from closed months. It issues a guardian invoice per wallet and original guardian. Checkout records the billing customer and payer so a later guardian change preserves the original debtor. Legacy purchases use the recorded guardian link. Regular class fees retain their existing student invoice customer. The credit invoice uses the purchase date, item, quantity and original unit price. Its payable amount is the credit-funded share. The collection counter lists the guardian invoices alongside regular fee invoices.

Checkout already recognized the sale. Issuing the monthly credit invoice debits invoice receivables and credits the exact wallet receivable account used by the original purchase journal. The wallet and purchase-link records keep billing idempotent across separate monthly requests. Voiding an invoice reopens its purchases for reissue and removes any related payment allocations through the existing finance reversals.

The Collection counter and finance API record payments against the guardian invoice. Paid allocations immediately reduce outstanding credit. Partial payments release whole-token capacity, rounded conservatively until the full token amount is repaid. Failed, replayed and unallocated payments preserve the outstanding balance. A family account sees only invoices billed to that account.

Enable checkout with the tenant's existing wallet credit flags and an approved credit policy. Live online merchants still require their separately configured integration. For rollback after a transfer invoice has posted, disable new credit checkout and preserve the migration and accounting records.
