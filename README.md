# Maikel Bot

Asisten AI personal berbasis Python — menggabungkan **chatbot berpersona** (CLI),
**monitoring & manajemen Mikrotik multi-router**, dan **integrasi WhatsApp**
untuk sistem Lab Management (Eduzone). Ditenagai LLM (Groq / Ollama / OpenRouter)
dengan pattern *tool-calling* yang anti-halusinasi terhadap data RouterOS.

## Daftar isi
- [Fitur](#fitur)
- [Arsitektur](#arsitektur)
- [Struktur project](#struktur-project)
- [Menjalankan (lokal, tanpa Docker)](#menjalankan-lokal-tanpa-docker)
- [Menjalankan (Docker, dev)](#menjalankan-docker-dev)
- [Deploy ke production (Swarm/tameng)](#deploy-ke-production-swarmtameng)
- [Environment variables](#environment-variables)
- [Endpoint API](#endpoint-api)
- [Persona & perintah CLI](#persona--perintah-cli)
- [Roadmap](#roadmap)

## Fitur

- **Chatbot AI berpersona** — 5 persona (`default`, `mikrotik_expert`, `formal`, `guru`, `teman`), histori percakapan tersimpan di PostgreSQL.
- **Monitoring Mikrotik multi-router** — resource (CPU/RAM/uptime), interface, PPPoE aktif, ARP table, IP address, semua lewat natural language. Router bisa ditambah/update/hapus lewat chat.
- **Anti-halusinasi** — LLM dipaksa hanya menjawab dari field yang benar-benar ada di data RouterOS, tidak boleh mengarang.
- **Alert & Netwatch** — notifikasi otomatis ke WhatsApp kalau ada kondisi kritis (interface down, CPU tinggi, dll) atau silent netwatch dari Mikrotik.
- **Integrasi WhatsApp (Fonnte)** — bot berbasis role (guru/admin/teknisi) dengan menu rule-based + mode chat AI bebas.
- **Webhook Laravel** — terima event dari Lab Management System (booking approved/pending) dan kirim notifikasi WA otomatis.
- **Auth berlapis** — akses ke data sensitif Mikrotik diproteksi password terpisah, dengan lockout setelah beberapa kali gagal.

## Arsitektur

```
                    ┌──────────────┐
                    │   main.py    │  → CLI interaktif (interfaces/cmd.py)
                    └──────┬───────┘
                           │
┌──────────────┐    ┌──────▼───────┐    ┌──────────────────┐
│   api.py     │───▶│ core/router  │───▶│ core/decision_    │
│ (FastAPI)    │    │ (intent →    │    │ engine (tool-     │
│ /chat        │    │  auth →      │    │ calling LLM)      │
│ /webhook/*   │    │  dispatch)   │    └─────────┬─────────┘
└──────────────┘    └──────────────┘              │
                                          ┌─────────▼─────────┐
                                          │ modules/mikrotik/  │
                                          │ services/          │
                                          │ mikrotik_api.py    │──▶ RouterOS API (raw socket)
                                          └────────────────────┘
                     ┌──────────────┐    ┌────────────────────┐
                     │ modules/wa/  │───▶│ services/fonnte.py │──▶ WhatsApp (Fonnte)
                     └──────────────┘    └────────────────────┘
                     ┌──────────────┐    ┌────────────────────┐
                     │modules/webhook│──▶│services/laravel_api│──▶ Lab Management (Laravel)
                     └──────────────┘    └────────────────────┘

Semua chat/auth/session state disimpan di PostgreSQL (services/database.py, pooled connection).
```

## Struktur project

```
maikel-bot/
├── main.py                  # Entry point CLI
├── api.py                   # Entry point FastAPI (webhook, chat API)
├── core/
│   ├── router.py            # Dispatcher: intent → auth → module/chat
│   ├── decision_engine.py    # Tool-calling engine (lihat SKILL.md)
│   ├── ai_engine.py          # Abstraksi provider LLM (Groq/Ollama/OpenRouter)
│   ├── intent_parser.py      # Deteksi intent dasar berbasis keyword
│   ├── auth.py               # Proteksi password akses data Mikrotik
│   ├── memory.py             # Histori percakapan (postgres/json)
│   └── config.py             # Persona & system commands
├── modules/
│   ├── mikrotik/             # Handler + service + alert + netwatch Mikrotik
│   ├── wa/                   # Handler WhatsApp berbasis role
│   ├── webhook/              # Handler webhook dari Laravel
│   └── lab/                  # Endpoint terkait Lab Management
├── services/
│   ├── database.py           # PostgreSQL (connection pool)
│   ├── mikrotik_api.py       # Client RouterOS API custom (raw socket)
│   ├── router_manager.py     # CRUD router multi-cabang
│   ├── identity.py           # Identifikasi user dari nomor WA
│   ├── fonnte.py              # Kirim pesan WhatsApp
│   ├── baileys.py             # Bridge WA alternatif
│   └── laravel_api.py         # Client API Laravel
├── interfaces/cmd.py         # CLI interaktif
├── config/
│   ├── settings.py           # Baca semua env var
│   ├── env.example           # Template .env (copy → .env)
│   └── modules.json          # Konfigurasi module
├── database/init.sql         # Schema PostgreSQL
├── Dockerfile                # Image app
├── docker-compose.yml        # Dev lokal (app + postgres)
├── docker-stack.yml          # Production — deploy ke Docker Swarm
├── deploy.sh                 # Build & deploy otomatis ke tameng
├── Makefile                  # Shortcut perintah dev
├── entrypoint.sh             # Tunggu Postgres siap sebelum start app
└── SKILL.md                  # Panduan arsitektur tool-calling & cara nambah skill
```

## Menjalankan (lokal, tanpa Docker)

```bash
python -m venv venv
source venv/bin/activate       # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp config/env.example .env
# edit .env: minimal isi GROQ_API_KEY, DB_*, MIKROTIK_*

# pastikan PostgreSQL lokal sudah jalan dan schema sudah di-load:
psql -U <user> -d <db> -f database/init.sql

python main.py cmd              # CLI interaktif
# atau
uvicorn api:app --reload        # API server di http://localhost:8000
```

## Menjalankan (Docker, dev)

```bash
cp config/env.example .env      # edit sesuai kebutuhan
make up                          # atau: docker compose up -d --build
make logs-app                    # tail log
make cli                         # masuk CLI interaktif di dalam container
make down                        # stop
```

Lihat `make help` untuk daftar shortcut lainnya (`shell`, `db-shell`, `clean`, dll).

## Deploy ke production (Swarm/tameng)

Production **tidak** memakai `docker-compose.yml` (karena `docker stack deploy`
tidak baca `build:` maupun `.env` secara otomatis) — pakai `docker-stack.yml` + `deploy.sh`.

```bash
cp config/env.example .env
# WAJIB diisi juga: SWARM_NETWORK (nama overlay network Swarm yang sudah ada di tameng)

./deploy.sh
# atau custom host/registry:
REMOTE_HOST=tameng REMOTE_USER=root ./deploy.sh
TRANSFER_MODE=registry REGISTRY_URL=registry.internal:5000 ./deploy.sh
```

Cek status setelah deploy:
```bash
ssh root@tameng "docker service ls | grep maikel-bot"
ssh root@tameng "docker service logs -f maikel-bot_app"
```

> **Catatan:** `DB_HOST` di `.env` untuk production harus mengarah ke PostgreSQL
> yang sesungguhnya dipakai (VM Database), bukan `postgres` (itu cuma nama service
> di `docker-compose.yml` buat dev lokal).

## Environment variables

Semua variabel yang dipakai ada di `config/env.example` (33 variabel, terbagi
per kategori: LLM provider, Database, Auth, Mikrotik, WhatsApp, Laravel).
Copy jadi `.env` lalu isi sesuai kebutuhan — jangan commit `.env` ke git.

## Endpoint API

| Method | Path                        | Fungsi                                      |
|--------|-----------------------------|----------------------------------------------|
| POST   | `/chat`                     | Kirim pesan ke bot, dapat balasan AI          |
| POST   | `/api/webhook/lab-session`  | Webhook dari Laravel (booking, dll)           |
| POST   | `/api/webhook/fonnte`       | Webhook pesan masuk WhatsApp (Fonnte)         |
| POST   | `/api/mikrotik/netwatch`    | Webhook Netwatch dari Mikrotik                |
| GET    | `/health`                   | Health check                                  |

## Persona & perintah CLI

Persona: `default`, `mikrotik_expert`, `formal`, `guru`, `teman` — ganti lewat `/persona <nama>`.

Perintah CLI: `/help`, `/persona`, `/clear`, `/history`, `/module`, `/router`, `/exit`.

## Roadmap

_(diisi sesuai rencana pengembangan berikutnya)_
