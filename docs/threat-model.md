# ShikshaOS pilot threat model

| Area | Abuse or failure | Current control | Verification remaining |
| --- | --- | --- | --- |
| Wallet and POS | Replayed charge, stock race or cross-school card use | Scoped card lookup, transactional stock and wallet locks, request-key uniqueness and append-only ledgers | Parallel purchase load and refund approval |
| Gate and biometrics | Unconsented identity enrollment or misuse of a scan | School flags, primary guardian consent, scoped gate roles and immutable events | Offline recognition validation and consent-linked deletion |
| CCTV | Exposure of camera credentials or unauthorized viewing | Tenant-isolated registry, encrypted connection envelope and role gates | Stream gateway token expiration, network allowlist and retention |
| Email provisioning | Wrong identity or provider access | Local fake adapter and tenant-scoped identity workflow | Test-domain permissions and recovery review |
| Dev role switcher | Demo sign-in exposed to live schools | DEBUG and host checks, demo tenant restrictions and startup refusal in production | Recheck reverse proxy and production settings in staging |

The PostgreSQL test suite checks enforced tenant policies on the current feature tables and verifies that sensitive ledgers and gate events retain append-only policies and triggers.
