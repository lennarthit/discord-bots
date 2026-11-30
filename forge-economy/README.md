# Forge Economy

Phase 1 foundation for the self-hosted Forge Economy system for the **Forged in Fire** Discord server. The project is isolated in this directory and does not alter other repository contents.

This phase provides the Python/Docker foundation, configuration, asynchronous SQLite access, initial SQLAlchemy schema and Alembic migration, and liveness/readiness health checks. It intentionally does not implement economy commands or any later-phase features. The virtual currency name is **Fire Coins**.

## Requirements

- Docker Engine and Docker Compose v2
- ARM64 or AMD64 host (the official Python base image supports Raspberry Pi 5 / Debian ARM64)
- A Discord bot application and bot token for the bot service

## Quick start

1. Copy `.env.example` to `.env` and set `DISCORD_TOKEN` to the token for your single Discord bot. Keep `.env` private.
2. Start the services:

   ```sh
   docker compose up --build -d
   ```

3. Check service status and logs:

   ```sh
   docker compose ps
   docker compose logs -f bot dashboard
   ```

4. The dashboard API is bound to `127.0.0.1:8000` by default. Check readiness locally:

   ```sh
   curl http://127.0.0.1:8000/health/ready
   ```

The API currently exposes only health endpoints; dashboard authentication and management features belong to later phases. Do not expose this Phase 1 endpoint to the public internet. If remote access is needed, wait for the authenticated dashboard implementation or use an appropriately secured private network.

The database and bot heartbeat are persisted in the `forge_data` Docker volume. To inspect logs, use `docker compose logs`. To stop without deleting data, use `docker compose down`. **Do not** use `docker compose down -v` unless you intend to delete the database volume.

## Configuration

See `.env.example` for supported environment variables. `DATABASE_URL` defaults to an asynchronous SQLite database at `/app/data/forge_economy.db` inside the container. Compose runs the Alembic migration once before starting the bot and dashboard.

## Database and migrations

Initial schema currently includes Discord users, wallets, transaction ledger records, and per-guild settings. Monetary amounts are integer Fire Coins; constraints reject negative balances and non-positive ledger amounts. Ledger idempotency keys are unique. More domain tables will be introduced in the phases that implement those features.

To apply migrations in the Compose environment:

```sh
docker compose run --rm migrate
```

To create a future migration after changing models:

```sh
docker compose run --rm --entrypoint alembic migrate revision --autogenerate -m "describe schema change"
```

Review generated migrations before committing them. Never edit an already-applied migration; add a new revision instead.

## Local development and tests

Python 3.12 or newer is recommended:

```sh
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
pytest
```

The bot and dashboard can also be started locally after applying migrations with `alembic upgrade head`:

```sh
python -m bot.main
uvicorn dashboard.main:app --host 127.0.0.1 --port 8000
```

## Phase boundary

This commit implements Phase 1 only. It does not include economy commands, rewards, event functionality, shop, inventory, administrative actions, dashboard login, or other later-phase behavior. Continue only after explicit approval.
