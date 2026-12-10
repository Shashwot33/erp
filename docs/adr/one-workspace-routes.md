# Staff workspace URLs

The revised architecture calls for role workspaces that can be opened directly and survive refresh. Staff navigation now reads the browser pathname under `/workspace/`. The existing role demo menu determines which screens can open in that demo. Backend permissions continue to authorize every API request.

The admin app restores the session from tab-scoped session storage on refresh. Signing out clears it, and the app restores demo sessions only when the demo is enabled. A production deployment must serve the admin app for direct requests under `/workspace/`, as Vite does locally.

This is the staff routing checkpoint for P1. The family portal and shared app shell are still separate work.
