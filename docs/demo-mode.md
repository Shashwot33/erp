# Local demo mode

Use a development instance dedicated to synthetic data. The demo selector issues authenticated sessions without asking for credentials, so keep the instance on a private workstation. Never enable demo mode for a real school. Production refuses to start when the backend flag is enabled.

1. Set `DEMO_ROLE_SWITCHER=true` and `VITE_DEMO_ROLE_SWITCHER=true` in the local `.env`.
2. Run `docker compose up -d --build --wait`.
3. Run `docker compose exec -T backend python backend/manage.py seed_demo_school`.
4. Open the admin app on port 5173 and choose a role. Parent and Student go to the portal on port 5174. The portal also offers direct Parent and Student entry.

The command creates `demo-school`, one login identity per seeded role, 30 students, two sections, example fees, timetable slots, exams and homework. It reuses an already-seeded demo school. The reserved slug cannot be repurposed when it already belongs to another school. If the portal uses a different local origin, set `VITE_DEMO_PORTAL_URL` for the admin Vite process.

The normal login and TOTP paths stay available. Demo tokens are limited to the synthetic tenant and become invalid when the backend flag is disabled. Finance actions that require recent TOTP still require it in the demo.
