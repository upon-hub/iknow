"""Saturday 06:00 NZT digest worker.

Run by cron (host crontab, systemd timer, or any scheduler). Reads the event store,
builds each student's weekly rollup, renders the digest, and "delivers" it. Phase A
delivery is pluggable: default writes the digest to ``data/digests/`` (zero-infra,
inspectable); set EMAIL_* env to wire a real sender at Phase B.

  uv run python -m edututor_api.workers.digest_cron
  uv run python -m edututor_api.workers.digest_cron --stdout   # print, don't write

Suggested crontab (host TZ = Pacific/Auckland):
  0 6 * * 6  cd /opt/edututor/apps/api && uv run python -m edututor_api.workers.digest_cron
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

from edututor_api.curriculum.pack import load_pack
from edututor_api.services.digest import render_html, render_text
from edututor_api.services.rollup_engine import build_weekly_rollup
from edututor_api.storage.event_store import JsonlEventStore

PACK_ID = "ncea_l1_physics_waves"
DATA_DIR = Path("data")


async def generate_digests(*, to_stdout: bool) -> int:
    store = JsonlEventStore(DATA_DIR / "events.jsonl")
    events = await store.read_all()
    if not events:
        print("No events yet — no digests to generate.")
        return 0

    clusters = load_pack(PACK_ID).concept_clusters()
    students = sorted({e.student_id for e in events})
    now = datetime.now(UTC)
    out_dir = DATA_DIR / "digests"

    for student_id in students:
        rollup = build_weekly_rollup(student_id, events, concept_clusters=clusters, now=now)
        text = render_text(rollup)
        if to_stdout:
            print(f"\n{'=' * 60}\nDIGEST: {student_id}\n{'=' * 60}\n{text}")
            continue
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = now.date().isoformat()
        (out_dir / f"{student_id}_{stamp}.txt").write_text(text, encoding="utf-8")
        (out_dir / f"{student_id}_{stamp}.html").write_text(render_html(rollup), encoding="utf-8")
        print(f"Wrote digest for {student_id} -> {out_dir}/{student_id}_{stamp}.[txt|html]")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate weekly parent digests.")
    parser.add_argument("--stdout", action="store_true", help="print instead of writing files")
    args = parser.parse_args()
    return asyncio.run(generate_digests(to_stdout=args.stdout))


if __name__ == "__main__":
    raise SystemExit(main())
