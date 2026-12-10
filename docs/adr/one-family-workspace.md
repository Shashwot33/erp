# ShikshaOS One family routes

The main app serves staff workspaces and the existing family UI at the same origin. Parent and Student enter under `/family/` and retain their selected screen across refresh. The family bundle loads when needed and uses the app's language preference. Its API and query cache remain separate from staff caches, and the backend continues to enforce child access.

The main production build reuses the portal's service worker and icons. It precaches the app shell, skips API requests, and opens the family workspace when a push notification is selected. The standalone portal remains available during deployment migration.

The admin workspace declares the PWA plugin already used in the repository so it can build the combined installable app. The combined deployment needs an SPA fallback for both `/workspace/` and `/family/`.
