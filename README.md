# Sansar ERP

Sansar ERP is a modular platform for schools in Nepal. The English and Nepali admin app supports sign-in and the people registry. The [kernel guide](docs/kernel.md) covers first-owner setup, API usage, and how to keep an existing scaffold database. The [architecture decisions](docs/adr) cover tenant isolation, calendars, and file storage.

## Run locally

Start Docker Desktop or Docker Engine with the Compose plugin. From the repository root on Windows PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build --wait
Invoke-RestMethod http://localhost:8000/api/v1/health/
```

On Linux or macOS with GNU Make:

```sh
cp .env.example .env
make up
curl --fail http://localhost:8000/api/v1/health/
```

The readiness endpoint returns `{"status":"ok"}` when PostgreSQL and Redis respond. Compose runs migrations before starting Django.

| Service | Local address |
| --- | --- |
| Admin | http://localhost:5173 |
| Family portal | http://localhost:5174 |
| API documentation | http://localhost:8000/api/v1/docs/ |
| OpenAPI schema | http://localhost:8000/api/v1/schema/ |
| Mailpit | http://localhost:8025 |
| MinIO console | http://localhost:9001 |

MinIO development credentials are in `.env`. PostgreSQL and Redis are available to the Compose services on the internal network.

## Check the scaffold

| Make target | Equivalent commands without Make |
| --- | --- |
| `make test` | `docker compose exec -T -e DJANGO_DB_RUNTIME_ROLE= backend pytest` and `docker compose exec -T frontend npm test` |
| `make lint` | `docker compose exec -T backend ruff check .`, `docker compose exec -T backend ruff format --check .`, `docker compose exec -T backend mypy backend`, `docker compose exec -T backend lint-imports`, `docker compose exec -T frontend npm run lint`, and `docker compose exec -T frontend npm run build` |
| `make migrate` | `docker compose exec -e DJANGO_DB_RUNTIME_ROLE= backend python backend/manage.py migrate` and `docker compose exec -e DJANGO_DB_RUNTIME_ROLE= backend python backend/manage.py provision_dev_db_role` |
| `make shell` | `docker compose exec backend python backend/manage.py shell` |
| `make down` | `docker compose down` |

Validate OpenAPI and run the sample Celery task:

```sh
docker compose exec -T backend python backend/manage.py spectacular --validate --fail-on-warn --file /tmp/sansar-schema.yml
docker compose exec -T backend celery -A config call config.tasks.ping
```

To install Git hooks for a native Python 3.12 environment, install `backend/requirements-dev.txt` into the active virtual environment and run `pre-commit install` from the repository root.
