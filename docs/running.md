# Running Justitia

Everything runs with Docker Compose: Postgres, the API (FastAPI), the web pages (Next.js),
Caddy for HTTPS, Garage for files, and Mailpit to catch emails during development.

## First start

1. Copy `.env.example` to `.env`. Fill in `JUSTITIA_MASTER_KEY` and `GARAGE_RPC_SECRET`; the
   file says how to create each one. Keep a copy of the master key outside the server: without
   it nobody can sign in and case keys cannot be opened.
2. `docker compose up -d --build`
3. Invite the first Admin. Everyone else is invited from the Admin's own screens.

       docker compose exec api python -m backend.api.create_admin you@firm.example

   Add `--print-link` to see the link instead of emailing it.
4. Open the emailed link. During development, emails are at http://localhost:8025.
   The browser warns about the certificate on `localhost`; that is expected there.

In a real installation, set `SITE_ADDRESS`, `APP_BASE_URL`, the `SMTP_` settings and strong
database passwords, and remove `COMPOSE_PROFILES=dev`.

To run only the database, as before: `docker compose up -d postgres`.

## Developing without rebuilding images

    docker compose --profile dev up -d postgres mailpit
    pip install -r backend/requirements.txt
    python -m backend.db.migrate
    SMTP_HOST=127.0.0.1 APP_BASE_URL=http://localhost:3000 uvicorn backend.api.app:app --reload
    cd frontend && npm install && API_URL=http://127.0.0.1:8000 npm run dev

## Tests

| Command | Covers |
| --- | --- |
| `python -m pytest tests/api` | The API and the database rules. Makes and drops its own database. |
| `cd frontend && npm run e2e` | The whole app in a browser. Needs the full stack running with an **empty** database, and adds test data to it. |

## Who can see a case

`case_members.access` decides, and Postgres row-level security enforces it on every case table,
so a query that forgets to check still returns nothing. Code that touches case data must say who
is asking:

    with db_session(case_id=case_id, user_id=user.id) as conn:

`access` is filled in by triggers: `owner` for the case's owner, `upload_only` for Clerks, `edit`
for other advocates. Never set it by hand. The Admin sees case names and members through
`admin_list_cases()` and nothing else.
