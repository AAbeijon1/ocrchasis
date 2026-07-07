.PHONY: build up down logs restart scale test apk

build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

restart: down up

scale:
	docker compose up -d --scale app=$(count)

test:
	curl -s http://localhost:8000/api/v1/health

apk:
	bash scripts/build-apk.sh
