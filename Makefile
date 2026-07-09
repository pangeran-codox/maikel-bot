.PHONY: help build up down restart logs logs-app logs-db ps shell cli db-shell clean deploy env-check

help: ## Tampilkan daftar perintah
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "\033[36m%-14s\033[0m %s\n", $$1, $$2}'

env-check: ## Cek .env sudah ada
	@[ -f .env ] || (echo "❌ .env belum ada. Jalankan: cp config/env.example .env" && exit 1)
	@echo "✅ .env ada."

build: env-check ## Build image app (docker compose, buat dev lokal)
	docker compose build

up: env-check ## Jalankan semua service di background (build kalau perlu)
	docker compose up -d --build

down: ## Stop semua service (data postgres tetap aman di volume)
	docker compose down

restart: ## Restart service app aja (tanpa rebuild)
	docker compose restart app

logs: ## Tail log semua service
	docker compose logs -f

logs-app: ## Tail log app doang
	docker compose logs -f app

logs-db: ## Tail log postgres (container shared, bukan bagian compose ini)
	docker logs -f postgres

ps: ## Status container
	docker compose ps

shell: ## Masuk shell container app (bash)
	docker compose exec app bash

cli: ## Jalankan interface CLI interaktif (interfaces/cmd.py) di dalam container
	docker compose run --rm app python main.py cmd

db-shell: ## Masuk psql ke database (container `postgres` yang shared)
	docker exec -it postgres psql -U $${DB_USER:-maikel} -d $${DB_NAME:-maikel_bot}

clean: ## Stop semua + hapus volume (HATI-HATI: data postgres ikut hilang)
	docker compose down -v

deploy: ## Build & deploy ke Swarm (tameng) — lihat deploy.sh buat opsi lengkap
	./deploy.sh
