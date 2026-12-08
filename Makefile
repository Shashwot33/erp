.PHONY: up down migrate test lint shell

up:
	docker compose up --build --wait

down:
	docker compose down

migrate:
	docker compose exec -e DJANGO_DB_RUNTIME_ROLE= backend python backend/manage.py migrate
	docker compose exec -e DJANGO_DB_RUNTIME_ROLE= backend python backend/manage.py provision_dev_db_role

test:
	docker compose exec -T -e DJANGO_DB_RUNTIME_ROLE= backend pytest
	docker compose exec -T frontend npm test

lint:
	docker compose exec -T backend ruff check .
	docker compose exec -T backend ruff format --check .
	docker compose exec -T backend mypy backend
	docker compose exec -T backend lint-imports
	docker compose exec -T frontend npm run lint
	docker compose exec -T frontend npm run build

shell:
	docker compose exec backend python backend/manage.py shell
