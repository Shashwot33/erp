# Kernel foundation

## Start and provision

On a new checkout, follow the [local startup instructions](../README.md) and create an owner.

```sh
docker compose exec backend python backend/manage.py provision_tenant_owner pilot "Pilot School" owner@example.test
```

Enter the owner password at the prompt. The command creates the tenant, seeds the seven default roles, and assigns Owner to the first membership. For an existing tenant, run `docker compose exec backend python backend/manage.py seed_roles pilot` to create missing default roles.

Run the same role-seeding command after enabling a new module on an existing tenant. It adds new built-in grants to the system roles. The owner can then sign into the admin app with the tenant slug to search, add, or edit a person.

A Prompt 1 database already has migrations recorded for Django's original user model. Use a fresh database for the kernel. To keep existing local data, create a second database and change only the database path in your local `.env`, then restart Compose.

```sh
docker compose exec postgres createdb -U sansar sansar_kernel
docker compose up --build --wait
```

Set the `DATABASE_URL` path to `/sansar_kernel` between those commands. The original PostgreSQL database remains in the existing volume.

## API

Use `X-Tenant: pilot` for local requests to `http://localhost:8000/api/v1/`. In production set `TENANT_BASE_DOMAIN` and `DJANGO_ALLOWED_HOSTS`, or assign a hostname to the tenant and allow that hostname in Django. Protected requests use `Authorization: Bearer <access>`. See the served [OpenAPI docs](http://localhost:8000/api/v1/docs/) for response and request schemas.

| Endpoint relative to `/api/v1/` | Purpose |
| --- | --- |
| `POST auth/login/` | Sign in with an email or international phone number and password |
| `POST auth/otp/request/`, `POST auth/otp/verify/` | Send and verify a development SMS code |
| `POST auth/totp/login/` | Complete the TOTP challenge returned by either login flow |
| `POST auth/totp/setup/`, `POST auth/totp/confirm/`, `POST auth/totp/disable/` | Configure or disable the second factor for the signed-in account |
| `POST auth/refresh/` | Rotate a refresh token |
| `POST auth/password-reset/request/`, `POST auth/password-reset/confirm/` | Reset through a one-time email or development SMS code |
| `GET auth/sessions/`, `DELETE auth/sessions/{session_id}/` | List or revoke your sessions |
| `GET me/` | Read your current tenant membership |
| `GET/POST users/`, `GET/PATCH/DELETE users/{member_id}/` | List, create, read, rename, or void tenant memberships |
| `GET/POST roles/`, `GET/PATCH/DELETE roles/{role_id}/` | Manage roles and their permission grants |
| `PUT/DELETE users/{member_id}/roles/{role_id}/` | Assign or revoke a role |
| `GET audit/` | Filter audit events by action, object, actor, or time |

The fake SMS adapter keeps development codes for five minutes. To see a code, replace `<challenge-id>` with the challenge returned by the request endpoint and run this inside the local Compose environment.

```sh
docker compose exec backend python backend/manage.py shell -c "from django.core.cache import cache; print(cache.get('dev:sms:<challenge-id>'))"
```

Password-reset emails go to Mailpit in development. Production SMS stays disabled until an adapter is configured. TOTP configuration changes invalidate existing tokens. Sign in again after confirming or disabling TOTP.

Owner and Admin can read the audit log and manage memberships. Role administration is reserved for Owners. The other five seeded roles start without grants until a module defines their permissions. Provision only new account identifiers through membership creation. Cross-tenant invitations and owner recovery are operational gaps for a later phase.

## Dependencies

- SimpleJWT provides JWT signing, token validation, and DRF bearer authentication.
- PyOTP provides authenticator-compatible TOTP.
- Cryptography provides authenticated encryption for TOTP secrets.

Use deployment-specific Django secrets. Keep the active production key stable or plan a rotation that includes TOTP recovery. Use a distinct restricted PostgreSQL runtime login, and configure migrations separately. The PostgreSQL superuser in local Compose is only for development provisioning and migrations.
