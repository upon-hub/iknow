"""Saturday digest renderer.

Turns a WeeklyRollup into a parent-ready email (HTML + plain text). Pure formatting —
no score leaks, intervention-window framing for negative states. Delivery is separate
(workers/digest_cron.py); this just produces the content so it's trivially testable.
"""

from __future__ import annotations

from edututor_api.models.domain.rollup import Trajectory, WeeklyRollup

_TRAJECTORY_ICON = {
    Trajectory.IMPROVING: "▲",
    Trajectory.STEADY: "▬",
    Trajectory.SLIPPING: "▼",
    Trajectory.NEW: "✦",
}


def render_text(rollup: WeeklyRollup) -> str:
    lines = [
        "EduTutor — Weekly Summary",
        f"Week of {rollup.week_start.date().isoformat()}",
        "",
        rollup.headline(),
        "",
        f"Sessions this week: {rollup.sessions_this_week}",
        f"Overall readiness: {rollup.readiness_pct}%",
        "",
    ]
    if rollup.owned_this_week:
        lines.append("Newly owned this week:")
        lines += [f"  + {c}" for c in rollup.owned_this_week]
        lines.append("")
    if rollup.intervention_windows:
        lines.append("Intervention windows (a chance to step in early):")
        lines += [f"  ! {c}" for c in rollup.intervention_windows]
        lines.append("")
    for cluster in rollup.clusters:
        lines.append(f"{cluster.cluster.title()} — {cluster.readiness_pct}% owned")
        for card in cluster.concepts:
            icon = _TRAJECTORY_ICON[card.trajectory]
            lines.append(f"  {icon} {card.concept_id}: {card.display_state.value}")
        lines.append("")
    lines.append("(Weekly rollup. No per-session detail by design.)")
    return "\n".join(lines)


def render_html(rollup: WeeklyRollup) -> str:
    state_color = {
        "Owned": "#3ecf8e",
        "Consolidating": "#f0b429",
        "At Risk": "#ff6b6b",
        "Untouched": "#8a96b3",
    }
    rows = []
    for cluster in rollup.clusters:
        rows.append(
            f'<tr><td colspan="2" style="padding:14px 0 6px;font-weight:700;">'
            f"{cluster.cluster.title()} — {cluster.readiness_pct}% owned</td></tr>"
        )
        for card in cluster.concepts:
            icon = _TRAJECTORY_ICON[card.trajectory]
            color = state_color.get(card.display_state.value, "#8a96b3")
            rows.append(
                f'<tr><td style="padding:4px 0;">{icon} {card.concept_id}</td>'
                f'<td style="padding:4px 0;text-align:right;color:{color};font-weight:600;">'
                f"{card.display_state.value}</td></tr>"
            )

    owned = (
        f'<p style="color:#3ecf8e;font-weight:600;">Newly owned: '
        f'{", ".join(rollup.owned_this_week)}</p>'
        if rollup.owned_this_week
        else ""
    )
    windows = (
        f'<p style="color:#ff6b6b;font-weight:600;">Intervention windows: '
        f'{", ".join(rollup.intervention_windows)}</p>'
        if rollup.intervention_windows
        else ""
    )

    return f"""\
<div style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;max-width:560px;
            margin:0 auto;color:#1b2440;">
  <h2 style="margin:0 0 4px;">EduTutor — Weekly Summary</h2>
  <div style="color:#8a96b3;font-size:13px;">Week of {rollup.week_start.date().isoformat()}</div>
  <p style="font-size:16px;font-weight:600;margin:16px 0 8px;">{rollup.headline()}</p>
  <div style="font-size:13px;color:#5a6275;">
    Sessions this week: <b>{rollup.sessions_this_week}</b> &nbsp;·&nbsp;
    Overall readiness: <b>{rollup.readiness_pct}%</b>
  </div>
  {owned}{windows}
  <table style="width:100%;border-collapse:collapse;font-size:14px;margin-top:10px;">
    {''.join(rows)}
  </table>
  <p style="color:#8a96b3;font-size:12px;margin-top:18px;">
    Weekly rollup only — no per-session or per-question detail, by design.
  </p>
</div>"""
