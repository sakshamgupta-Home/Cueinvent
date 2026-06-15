# Cueinvent — Local Setup Guide

This is the **Cuemath D2C inventory system**, built on a fork of
[InvenTree](https://docs.inventree.org). We **configure and extend** InvenTree (we do
not delete its code) — see [DESIGN-cueinvent.md](../DESIGN-cueinvent.md) for the why.

This guide gets the whole thing running on your machine, step by step, with the exact
Cuemath configuration applied. Follow it top to bottom.

---

## 0. What you'll have running

| Piece | URL | Purpose |
|---|---|---|
| Backend API + Admin | http://localhost:8000/admin/ | Django admin — see/edit all data |
| REST API root | http://localhost:8000/api/ | JSON API |
| React UI ("platform") | http://localhost:8000/web/ | The product UI (needs frontend, step 7) |
| Postgres | localhost:5433 | Database (Docker container) |

Default login (created in step 5): **`admin`** / **`cuemath123`**

---

## 1. Prerequisites

Install these once (macOS / Homebrew shown):

```bash
# Python 3.11 (InvenTree's target version), Node, Yarn, Docker, and the
# native libraries WeasyPrint needs for PDF reports.
brew install python@3.11 node pango gdk-pixbuf libffi cairo
npm install -g yarn
# Docker Desktop must be installed and running (for Postgres).
```

Check:
```bash
python3.11 --version   # 3.11.x
node --version
yarn --version
docker ps              # Docker daemon must respond
```

---

## 2. Database (PostgreSQL via Docker)

We run a **dedicated** Postgres container on port **5433** (so it never clashes with any
other local Postgres on 5432):

```bash
docker run -d --name cueinvent-postgres \
  -e POSTGRES_USER=cueinvent \
  -e POSTGRES_PASSWORD=cueinvent \
  -e POSTGRES_DB=cueinvent \
  -p 5433:5432 postgres:16-alpine

# verify
docker exec cueinvent-postgres pg_isready -U cueinvent   # -> accepting connections
```

To start/stop it later: `docker start cueinvent-postgres` / `docker stop cueinvent-postgres`.

---

## 3. Environment file

The repo ships `.env.example`. Copy it to the gitignored `dev/.env` and load it:

```bash
mkdir -p dev
cp .env.example dev/.env

# Load it into your shell (do this in EVERY new terminal before running commands):
set -a; source dev/.env; set +a
```

`dev/.env` sets the database connection, enables the plugin system, points at our custom
plugin directory, sets dev data dirs, and (macOS) the WeasyPrint library path. It is
gitignored, so secrets never get committed.

---

## 4. Python virtual environment + dependencies

```bash
# from the repo root
python3.11 -m venv venv
source venv/bin/activate

pip install --upgrade pip
pip install invoke

# Install backend deps (runtime + dev). NOTE: install BOTH — '--dev' alone omits runtime deps.
invoke install --dev
pip install -r src/backend/requirements.txt
pip install "psycopg[binary,pool]==3.3.4"      # PostgreSQL driver (psycopg v3)
```

> Reminder: every new terminal needs `source venv/bin/activate` **and**
> `set -a; source dev/.env; set +a`.

---

## 5. Initialise the database

```bash
source venv/bin/activate
set -a; source dev/.env; set +a

# Run migrations (creates all tables in Postgres)
invoke migrate

# Create the admin user (non-interactive)
cd src/backend/InvenTree
DJANGO_SUPERUSER_PASSWORD=cuemath123 \
  python manage.py createsuperuser --noinput --username admin --email admin@cuemath.com
cd ../../..
```

---

## 6. Apply the Cuemath configuration (the important step)

This is what tailors a generic InvenTree into the Cuemath D2C system — idempotent, safe to
re-run:

```bash
cd src/backend/InvenTree
python manage.py seed_cuemath
cd ../../..
```

It:
- toggles system settings (hides Stocktake/Project-codes; enables Return/Transfer orders,
  barcode, labels, reports, scheduled plugins);
- creates two permission groups: **Admin** (full) and **Operator** (stock-focused; Build/BOM
  hidden — the warehouse operator's ≤3-tap view);
- seeds the three stock locations: **IN-WH**, **TRANSIT-AMZ**, **AMZ-US**;
- seeds a sample SKU (`NECK-PRO-STD-V6`, reorder point 370) with 400 units opening stock.

Skip the demo data with `python manage.py seed_cuemath --no-sample`.

---

## 7. Run it

Open **three terminals** (each with venv + env loaded):

```bash
# Terminal 1 — backend API + admin
source venv/bin/activate; set -a; source dev/.env; set +a
cd src/backend/InvenTree && python manage.py runserver 0.0.0.0:8000

# Terminal 2 — background worker (required for scheduled plugin jobs, e.g. the DRR report)
source venv/bin/activate; set -a; source dev/.env; set +a
invoke worker

# Terminal 3 — React frontend dev server (the product UI, hot-reload)
source venv/bin/activate; set -a; source dev/.env; set +a
invoke int.frontend-install      # first time only
invoke dev.frontend-server       # serves the UI (it will print the URL)
```

Now open:
- **Admin / data:** http://localhost:8000/admin/  (log in as admin / cuemath123)
- **Product UI:** the URL printed by the frontend dev server (proxies to the backend)

---

## 8. See the Cuemath pieces working

**Locations & stock:** Admin → Stock → Stock Locations → you'll see IN-WH / TRANSIT-AMZ /
AMZ-US, and the sample SKU with 400 units in IN-WH.

**Plugins:** Admin → Plugins (or Settings → Plugins in the React UI) → you'll see the five
`cuemath-*` plugins. Open **Cuemath DRR Daily Report** and paste a Slack Incoming Webhook URL
into its `SLACK_WEBHOOK_URL` setting.

**Fire the daily DRR report on demand** (no need to wait for the daily schedule):

```bash
cd src/backend/InvenTree
python manage.py cuemath_drr_test            # computes + posts to Slack (if webhook set)
python manage.py cuemath_drr_test --no-send  # computes + prints only
```

Example output:
```
*Cuemath IMS - Daily Inventory Report*
• *NECK-PRO-STD-V6* — stock 400 | DRR 0.00/day (7d 0.00, 30d 0.00) | cover ∞ | ROP 370
```

(DRR is 0 until there are sales; record a Sales Order shipment and re-run to see it move.)

---

## 9. The custom plugins (what's live vs scaffolded)

| Plugin | Slug | Status |
|---|---|---|
| DRR Daily Report → Slack | `cuemath-drr-report` | **Working** (needs a Slack webhook URL) |
| Shopify connector | `cuemath-shopify` | Scaffold (needs Shopify creds) |
| Aramex manifest / deduction | `cuemath-aramex` | Scaffold (needs Aramex creds) |
| Amazon FBA mirror | `cuemath-amazon` | Scaffold (needs SP-API creds) |
| Dispatch SLA monitor | `cuemath-sla` | Scaffold (rules to lock at design review) |

Plugin code lives in `src/backend/InvenTree/plugins/cuemath_*.py`. Scaffolds have their
settings + schedules wired and a `TODO (needs credentials)` body.

---

## 10. Troubleshooting

- **`ModuleNotFoundError: structlog`** — you ran only `invoke install --dev`; also run
  `pip install -r src/backend/requirements.txt`.
- **`INVENTREE_STATIC_ROOT not specified`** — `dev/.env` not loaded; run
  `set -a; source dev/.env; set +a`.
- **`cannot load library 'libgobject-2.0-0'` / WeasyPrint** — install the native libs
  (`brew install pango gdk-pixbuf cairo`) and ensure `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib`
  is set (it's in `dev/.env`).
- **DB connection refused** — the Postgres container isn't running: `docker start cueinvent-postgres`.
- **Plugins not showing** — confirm `INVENTREE_PLUGINS_ENABLED=True` and
  `INVENTREE_PLUGIN_DIR=plugins` are loaded, then restart the server.
- **Scheduled jobs never run** — the **worker** (Terminal 2) must be running.

---

## 11. Keeping up with upstream InvenTree

Because we didn't fork-and-strip, we can still pull upstream fixes/security patches:
the GitHub "Sync fork" button, or `git fetch upstream && git merge upstream/master`.
Our changes are additive (the `cuemath_*` plugins, the `seed_cuemath` command, env files),
so merges stay clean.
