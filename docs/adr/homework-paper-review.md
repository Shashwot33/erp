# Record paper homework in the submission register

## Decision

Paper hand-ins use the existing homework submission record. The assigned teacher selects an eligible student and enters the actual receipt date in AD. Existing late-submission rules apply. An online submission and a paper submission cannot replace each other.

Teachers explicitly share marks and feedback. Marks support two decimal places, and changes require the latest submission version. Linked guardians and the student see the shared review in Homework. The existing tenant and student access rules apply.

## Review notifications

Each newly published review version queues one in-app message for the student account and each active linked guardian account in the same tenant. An identical retry leaves the inbox unchanged. Messages appear in the Family Portal overview after the notification worker delivers them. They direct recipients to Homework, where access to the marks and feedback is checked.

Homework review notices open the review by notification ID. The API resolves the stored submission reference for the signed-in inbox owner and checks the current student or guardian relationship before returning the latest published marks and feedback. Existing notices use the same stored reference, so they also open the review. The detail response is audited and excluded from offline caching.

## Read state

Each delivered in-app message has a read timestamp scoped to its recipient and tenant. Opening an authorized homework review marks its notification read through an explicit request. Repeating the request preserves the original timestamp. The unread count includes all delivered in-app messages for the signed-in account. Existing messages start unread because earlier versions did not record opens.

Mark all as read applies to every delivered in-app notification in the current recipient's tenant, including older pages. It preserves existing read timestamps and refreshes the inbox and unread count from the server after the request succeeds.

School Updates defaults to All. The Unread filter applies to the recipient's delivered notifications before pagination, so older unread updates are included. Each filter starts on the first page when selected and uses its own cached results.

Recipients can mark a read notification unread from All. This clears its read timestamp so it returns to Unread and counts again. Repeating the action leaves the notification unread, and reopening an authorized homework review marks it read again.

Archived notifications live under Archived. All, Unread, the unread count, and Mark all as read cover the active inbox. Archive and restore preserve the current read status. Restoring an unread notification returns it to the Unread list and count. Archive and restore are scoped to the current recipient and tenant.

Recipients can select multiple notifications on the current page and archive or restore them together. The server checks ownership and tenant for the entire selection before changing any row. A batch preserves read timestamps, and replaying it preserves archive timestamps for rows already in the requested state.

Select all toggles only the notifications on the current page. A mixed selection displays an indeterminate checkbox and becomes fully selected on the next click. Changing the page or filter clears the selection.

School Updates supports marking selected notifications read or unread in one request. The server validates the whole batch before changing it and preserves timestamps on notifications already in the requested state. After a successful change, the portal refreshes the unread count and filter results.

Undo restores the exact timestamps changed by the last bulk archive, restore, read, or unread action. The server signs an undo token for the recipient and tenant with a ten-minute lifetime. If a notification changed after the bulk action, the server rejects the undo instead of overwriting the newer state. The portal refreshes the active filters and unread count after undo.

Mark all as read supports Undo across every inbox page. A batch marker tracks only the notifications the action changed. Undo clears the read status for those notifications and leaves previously read notifications and subsequent edits intact.

Individual notification actions in School Updates use the same undo flow as selected actions. Opening a homework review still marks its notification read automatically. Use the explicit Mark as read button in School Updates for a read action that offers Undo.

School Updates searches notification titles and message text without requiring matching capitalization. The server applies search and the current inbox filter before pagination. The unread badge still counts all active unread notifications for the account.

School Updates can filter by the notification's delivery date in Nepal time. The start and end dates are inclusive and can be used independently. Date filters combine with search and the current inbox filter before pagination.

Quick date filters use Nepal calendar days. Today means the current day, and Last 7 days and Last 30 days include today. Selecting a quick filter replaces custom dates and keeps the current inbox filter and search input.

School Updates defaults to Newest first by delivery time. Oldest first reverses the delivery order across all matching pages. Switching the order returns to page one and keeps the current search, date settings, and inbox filter.

School Updates defaults to All types. Homework uses the registered homework review template code, including existing notices. General includes other in-app notifications. Type filters apply before pagination alongside search, date, sort, and inbox state.

Clear all filters restores All, All types, and Newest first. It clears search and both date modes, returns to page one, and clears the current selection.

School Updates remembers applied filters across refreshes within the signed-in browser tab. The portal stores them in the account session, starts on page one after refresh, and clears the stored filters when the account changes or Clear all filters restores the defaults.

School Updates stores applied filters per account and tenant. A new sign-in or device loads the saved account settings. Local session settings are a fallback when the account settings are unavailable, and migrate on first load if the account has never saved filters. Clear all filters saves the defaults to the account.
