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

## Choosing a host — cost vs ease vs NZ data residency

The app is **one always-on container + a small persistent file** (the JSONL event
store). That rules out scale-to-zero serverless (Vercel / Cloud Run / Lambda): their
filesystems are ephemeral and would wipe mastery history. Pick from always-on hosts
with a persistent disk:

| Platform | ~Monthly | Ease | NZ/AU region | Best for |
|---|---|---|---|---|
| **Hetzner CX22** | **~NZ$7** | Easy | EU only ⚠️ | Absolute cheapest, personal pilot only |
| **DigitalOcean droplet (SYD1)** | **~US$6** | Easy | **Sydney ✅** | **Recommended** — cheap + AU residency |
| Fly.io | ~US$3–5 + vol | Easy-ish | Sydney ✅ | CLI-first deploys |
| Railway | ~US$5 + usage | Easiest UI | US/EU ⚠️ | Beginner-friendly, no AU |
| **Azure Container Apps** | ~US$15–40+ | Harder | Sydney ✅ | **Productisation** (roadmap target) |
| Vercel / Cloud Run / Lambda | — | Easy | varies | ❌ Avoid: ephemeral disk wipes events |

**Recommendation:** start on a **DigitalOcean Sydney droplet** — cheapest option that
also keeps data in AU (matters the moment you show a parent). A droplet is just an
Ubuntu box, so the same `scripts/deploy_ubuntu.sh` runs on it unchanged. Move to
**Azure Container Apps** only when you productise.

Two scripted cloud paths are provided:
- `scripts/deploy_droplet.sh` — provisions a DO Sydney droplet + auto-deploys (Option E).
- `scripts/deploy_azure.sh` — deploys to Azure Container Apps, australiaeast (Option F).

---

## Option A — One command (any host with Docker)

```bash
git clone https://github.com/upon-hub/iknow && cd iknow
docker compose up --build           # -> http://localhost:8000

# with live Claude grading:
ANTHROPIC_API_KEY=sk-ant-... docker compose up --build
```

The named volume `iknow_data` persists events/digests across restarts.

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

`/etc/systemd/system/iknow.service`:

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
sudo systemctl enable --now iknow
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

## Option E — DigitalOcean Sydney droplet (recommended cloud path)

Cheapest always-on option with AU/NZ data residency. The script provisions an Ubuntu
24.04 droplet in SYD1 and uses cloud-init to auto-run `deploy_ubuntu.sh` on first
boot — so the box is live with no manual SSH.

**Prerequisites (on your machine):**
1. Install `doctl` and authenticate: `doctl auth init` (paste a DO API token).
2. Upload an SSH key to DigitalOcean, then find its id: `doctl compute ssh-key list`.

**Deploy:**
```bash
SSH_KEY_ID=12345678 ./scripts/deploy_droplet.sh
# with live grading + a bigger box:
SSH_KEY_ID=12345678 ANTHROPIC_API_KEY=sk-ant-... SIZE=s-1vcpu-2gb ./scripts/deploy_droplet.sh
```

The script prints the public IP. Give it ~3–5 minutes (first boot installs Docker and
builds the image), then open `http://<ip>:8000`.

> The `s-1vcpu-1gb` (~US$6/mo) box builds fine but is tight; if the Docker build is
> killed (OOM), use `SIZE=s-1vcpu-2gb` (~US$12/mo) or build the image elsewhere and
> pull it.

**HTTPS with a real domain:** point an A record at the droplet IP and add Caddy
(automatic TLS):

`/etc/caddy/Caddyfile`:
```
tutor.example.com {
    reverse_proxy localhost:8000
}
```
```bash
sudo apt install -y caddy && sudo systemctl reload caddy
```

**Destroy when done:** `doctl compute droplet delete iknow`

---

## Option G — Fly.io (Sydney; easiest with AU residency)

Fly auto-builds the `Dockerfile`, runs in Sydney (`syd`) for NZ data residency, and
the repo ships a ready `fly.toml`. **One app only** — FastAPI serves both the API and
the embedded UI, so there is *no* separate frontend app to create.

**First-time setup (from repo root):**
```bash
# install the CLI once: https://fly.io/docs/flyctl/install/
fly auth login
fly launch --no-deploy --copy-config --name iknownz --region syd
fly volumes create iknow_data --region syd --size 1     # persists the event store
fly deploy
fly open                                                 # https://iknownz.fly.dev
```

Optional live grading: `fly secrets set ANTHROPIC_API_KEY=sk-ant-...`

**Custom domain (iknow.co.nz):**
```bash
fly certs add iknow.co.nz          # then add the A/AAAA + _acme-challenge records it prints
fly certs add www.iknow.co.nz      # optional www
```
Fly issues a Let's Encrypt cert automatically once DNS resolves.

### Naming gotcha (why you might see extra apps)

Fly app names are **globally unique** and become your URL. If you ran `fly launch`
before this config existed, you may have leftover apps:
- **`iknow-<suffix>`** — Fly's default `<dir>-<random>` name (your folder is `iknow`).
- **`edututor-web` / `edututor-api`** — from the *old* two-tier idea (separate
  Next.js web + API). **That split no longer exists** — the app is a single service.

You only need **one** app named **`iknow`** (matches `fly.toml`). Remove the rest:
```bash
fly apps list
fly apps destroy edututor-web      # orphan from the obsolete two-app layout
fly apps destroy edututor-api      # obsolete name; we standardise on 'iknow'
fly apps destroy iknow-me2v8q      # Fly's auto-named throwaway
# keep ONLY 'iknow' (the name in fly.toml, matching iknow.co.nz)
```

> If `fly apps destroy iknow` is needed to free the bare name (e.g. it was taken by a
> throwaway), destroy it first, then `fly launch ... --name iknow` recreates it clean.

> Redeploy after changes: `fly deploy`. Data on the volume is untouched by deploys.

### Hands-off auto-deploy (CI/CD)

`.github/workflows/deploy.yml` redeploys to Fly **on every push to `main`, after CI
passes** — so once it's set up you never run `fly deploy` by hand again.

One-time setup:
```bash
fly tokens create deploy -x 999999h        # prints a token
```
Then add it as a repo secret: **GitHub → Settings → Secrets and variables → Actions
→ New repository secret**, name `FLY_API_TOKEN`, paste the token.

That's it. Future `git push` to main → CI (ruff/mypy/pytest) → `flyctl deploy` →
live. The volume (and its data) is untouched by deploys. Until the secret exists the
deploy step skips cleanly with a warning (CI itself is unaffected). You can also
trigger it manually from the **Actions** tab (“Run workflow”).

---

## Cleaning up leftover / abandoned cloud resources

If you tried more than one platform, tear down what you're not using so it stops
costing money. Run these from your own machine (authenticated CLIs).

**DigitalOcean** — list everything, then delete the droplet and any orphaned volume:
```bash
doctl compute droplet list                  # find the droplet (likely named 'iknow' or 'edututor')
doctl compute droplet delete <name-or-id>

doctl compute volume list                   # orphaned block volumes still bill even with no droplet
doctl compute volume delete <volume-id>

# if you reserved a floating IP or created a project, also:
doctl compute reserved-ip list && doctl compute reserved-ip delete <ip>
```

**Fly.io** — keep only `iknow`:
```bash
fly apps list
fly apps destroy edututor-web edututor-api iknow-me2v8q   # any name that isn't 'iknow'
fly volumes list -a iknow                                 # confirm one volume remains
```

**Azure** — one command removes the whole resource group:
```bash
az group delete -n rg-iknow --yes
```

> Rule of thumb: a deleted droplet/app does **not** always delete its attached volume
> or reserved IP — check those lists explicitly or they keep billing.

---

## Option F — Azure Container Apps (productisation target)

The roadmap's AU-East target. **Not the cheapest** — use it when you productise and
need residency/compliance/scale, not for two students. Scripted:

```bash
./scripts/deploy_azure.sh
# with live grading:
ANTHROPIC_API_KEY=sk-ant-... ./scripts/deploy_azure.sh
```

What it does: registers providers, creates `rg-iknow` in `australiaeast`, runs
`az containerapp up` (builds the Dockerfile in the cloud, pushes to ACR, deploys with
external ingress on port 8000), provisions an **Azure Files share mounted at
`/app/apps/api/data`** so the event store survives revisions, and wires
`ANTHROPIC_API_KEY` as a secret if provided. Prints the HTTPS FQDN.

> The volume mount is the one step that may need a confirm in the Portal (Container
> App → Volumes → add the `iknow-storage` Azure Files mount at
> `/app/apps/api/data`) depending on CLI version. At Phase B, swapping the JSONL store
> for managed Postgres is a drop-in — the event-store interface is already async.

**Tear down everything:** `az group delete -n rg-iknow --yes`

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
docker compose up --build -d          # or: systemctl restart iknow
```

The event store volume is untouched by redeploys, so history is preserved.

---

## What changes at Phase B (not now)

- Swap the JSONL event store for managed Postgres (async interface already in place).
- Real email delivery for digests.
- Auth (passwordless), per-tenant isolation, secrets in a vault.
- Observability (OpenTelemetry → Grafana), cost alerts.

None of these are needed to run, demo, or pilot with two students.
