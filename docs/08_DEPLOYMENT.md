# EduTutor AI — Deployment Guide (Phase A MVP)

The Phase-A MVP is **one container, one port, zero external infrastructure** — no
Postgres, Redis, or NATS required. State (append-only event store + generated
digests) lives in a single mounted volume. This makes it deployable anywhere:
local Ubuntu, a cheap VPS, or Azure.

> Grading runs **offline** by default (answer-responsive heuristic, no secret needed),
> so a demo works the moment the container is up. Set `ANTHROPIC_API_KEY` to switch
> to live Claude grading.

---

## What you need from the start (minimum)

| To run the demo | To run with live Claude grading |
|---|---|
| Docker (or Python 3.12 + uv) | the above **+** an `ANTHROPIC_API_KEY` |
| A host with a free port (8000) | (optional) a domain + reverse proxy for HTTPS |

Nothing else. No managed DB, no message broker, no cloud account required for the
demo. Those only enter at Phase B (productisation), per the roadmap.

---

## Option A — One command (any host with Docker)

```bash
git clone https://github.com/upon-hub/iknow && cd iknow
docker compose up --build           # -> http://localhost:8000

# with live Claude grading:
ANTHROPIC_API_KEY=sk-ant-... docker compose up --build
```

The named volume `edututor_data` persists events/digests across restarts.

> Note: build pulls `python:3.12-slim` and the `uv` image from public registries.
> (In a network-restricted sandbox this pull can be blocked; on a normal host it
> just works.)

---

## Option B — No Docker (bare Python on Ubuntu)

```bash
# Ubuntu 22.04+/24.04
sudo apt update && sudo apt install -y python3.12 git
curl -LsSf https://astral.sh/uv/install.sh | sh        # installs uv

git clone https://github.com/upon-hub/iknow && cd iknow/apps/api
uv sync                                                  # installs deps from uv.lock

# run (foreground):
uv run uvicorn edututor_api.main:app --host 0.0.0.0 --port 8000
```

Open `http://<host-ip>:8000`. Set `ANTHROPIC_API_KEY` in the environment (or an
`.env` file in `apps/api/`) for live grading.

### Run it as a service (systemd, survives reboot)

`/etc/systemd/system/edututor.service`:

```ini
[Unit]
Description=EduTutor API
After=network.target

[Service]
WorkingDirectory=/opt/iknow/apps/api
Environment=ANTHROPIC_API_KEY=
ExecStart=/root/.local/bin/uv run uvicorn edututor_api.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl enable --now edututor
```

### Saturday digest (cron)

The weekly parent digest is a separate worker. Schedule it for Saturday 06:00 NZ:

```bash
# crontab -e   (set the host timezone to Pacific/Auckland, or adjust the hour)
0 6 * * 6  cd /opt/iknow/apps/api && /root/.local/bin/uv run python -m edututor_api.workers.digest_cron
```

It writes `data/digests/<student>_<date>.{txt,html}`. Wiring an actual email sender
is a Phase-B task (the renderer already produces the HTML body).

---

## Option C — VPS (DigitalOcean / Hetzner / Linode)

Identical to Option A or B on any Ubuntu droplet. For a public URL with HTTPS, put
Caddy in front (automatic TLS):

`Caddyfile`:

```
tutor.example.com {
    reverse_proxy localhost:8000
}
```

```bash
sudo apt install -y caddy && sudo systemctl reload caddy
```

That's the whole production setup for Phase A: one container + Caddy.

---

## Option D — Azure (matches the roadmap's AU-East target)

The image is a standard container, so the cheapest path is **Azure Container Apps**
in `australiaeast` (Sydney — NZ data residency):

```bash
az group create -n rg-edututor -l australiaeast

az containerapp up \
  --name edututor-api \
  --resource-group rg-edututor \
  --location australiaeast \
  --source . \
  --ingress external --target-port 8000 \
  --env-vars ANTHROPIC_API_KEY=secretref:anthropic-key
```

`az containerapp up` builds from the Dockerfile, pushes to ACR, and deploys. For the
event store to survive revisions, mount an Azure Files share at
`/app/apps/api/data` (Container Apps storage), or move to managed Postgres at Phase B
(the event store interface is already async, so it's a drop-in swap).

> Phase-A reality check: for two students, Options A–C on a $5–10/mo VPS are simpler
> and cheaper than Azure. Use Azure when you productise and need AU data residency.

---

## Health & smoke check

```bash
curl http://localhost:8000/api/health
# {"status":"ok","grading":"offline-heuristic"|"live-claude", ...}
```

Then open the root URL and run a session — the parent dashboard should light up and
the weekly rollup + digest preview should populate.

---

## Upgrade / redeploy

```bash
git pull
docker compose up --build -d          # or: systemctl restart edututor
```

The event store volume is untouched by redeploys, so history is preserved.

---

## What changes at Phase B (not now)

- Swap the JSONL event store for managed Postgres (async interface already in place).
- Real email delivery for digests.
- Auth (passwordless), per-tenant isolation, secrets in a vault.
- Observability (OpenTelemetry → Grafana), cost alerts.

None of these are needed to run, demo, or pilot with two students.
