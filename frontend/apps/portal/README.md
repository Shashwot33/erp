# ShikshaOS family portal

Start Docker Compose and open [the portal](http://localhost:5174). The portal build registers a Workbox service worker on localhost or a secure context. The admin application serves teacher tools separately.

In development, provide the tenant slug and use a phone number linked to a parent or student account. To retrieve an OTP, use the fake SMS instructions in the [kernel guide](../../../docs/kernel.md). SMS and payment use development adapters. Web Push subscriptions require a public VAPID key in `VITE_WEB_PUSH_KEY`; sending push messages requires a delivery provider.

Dexie caches read-only responses for the active session for up to one hour and clears that session's data on sign-out. The app shell opens offline. If the page reloads while offline, an online sign-in is required to restore access to family data.
