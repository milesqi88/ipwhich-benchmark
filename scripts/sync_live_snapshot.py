#!/usr/bin/env python3
"""Sync sanitized live radar snapshots from ipwhich.com/api/live/status into this repo.

Fetches the public read-only JSON endpoint, verifies zero-IPv4 / zero-credential
sanitization via scan_secrets.py, writes live/latest.json and live/daily/YYYY-MM-DD.json,
and refreshes the auto-generated table inside README.md.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from datetime import timedelta, timezone, datetime, UTC
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scan_secrets import scan_bytes

SHANGHAI_TZ = timezone(timedelta(hours=8))
DEFAULT_STATUS_URL = "https://ipwhich.com/api/live/status?days=7&probe=all"
START_MARKER = "<!-- LIVE_RADAR_START -->"
END_MARKER = "<!-- LIVE_RADAR_END -->"

STATUS_BADGE = {
    "ok": "正常",
    "degraded": "波动",
    "down": "异常",
}


def render_markdown_section(data: dict[str, Any]) -> str:
    summary = data.get("summary") or {}
    probes = data.get("probes") or []
    merchants = data.get("merchants") or []
    events = data.get("events") or []

    if not merchants:
        return (
            f"{START_MARKER}\n"
            "> 实时探针看板已上线：[ipwhich.com/live/](https://ipwhich.com/live/)（等待首批探针上报后每日 23:15 自动同步近 7 天晚高峰战报）。\n"
            f"{END_MARKER}"
        )

    probe_desc = " · ".join(f"{p.get('probeLabel')}（{p.get('networkLabel')}）" for p in probes)
    updated = str(summary.get("lastProbedAt") or data.get("generatedAt") or "")[:16].replace("T", " ") + " UTC"
    lines = [
        START_MARKER,
        f"> 实时看板：[ipwhich.com/live/](https://ipwhich.com/live/) · 活跃探针：{probe_desc} · 最近自动更新：`{updated}`",
        "",
        "| 服务商 | 当前状态 | 晚高峰 7 天中位 | 7 天在线率 | Netflix / AI 解锁 | 纯净度中位 | 各探针最新测速 |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in merchants:
        st = STATUS_BADGE.get(str(m.get("status", "")), str(m.get("status", "—")))
        spd = m.get("eveningMedianMbps") if m.get("eveningMedianMbps") is not None else m.get("latestSpeedMbps")
        spd_txt = f"**{round(spd)} Mbps**" if spd is not None else "仅心跳"
        up_txt = f"{m.get('uptimePct', '—')}%"
        nf_txt = f"{m.get('netflixOk', '—')}/{m.get('netflixTotal', '—')}"
        ai_txt = f"{m.get('aiOk', '—')}/{m.get('aiTotal', '—')}"
        pur_txt = f"{round(m['purityMedian'])} / 100" if m.get("purityMedian") is not None else "—"
        probe_bits = []
        for p in (m.get("probeReadings") or [])[:3]:
            ps = f"{round(p['speedMbps'])}M" if p.get("speedMbps") is not None else "心跳"
            probe_bits.append(f"{p.get('probeLabel')}: {ps}")
        lines.append(
            f"| **{m.get('name')}** | {st} | {spd_txt} | {up_txt} | NF {nf_txt} · AI {ai_txt} | {pur_txt} | {' / '.join(probe_bits) or '—'} |"
        )

    if events:
        lines.append("")
        lines.append("**近期自动预警（最新 3 条）**：")
        for ev in events[:3]:
            lines.append(f"- `{str(ev.get('occurredAt', ''))[:16].replace('T', ' ')}` {ev.get('summary', '')}")

    lines.append(END_MARKER)
    return "\n".join(lines)


def update_readme(readme_path: Path, section_md: str) -> bool:
    text = readme_path.read_text(encoding="utf-8")
    if START_MARKER not in text or END_MARKER not in text:
        return False
    before, rest = text.split(START_MARKER, 1)
    _, after = rest.split(END_MARKER, 1)
    updated = before + section_md + after
    if updated == text:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True


def sync_snapshot(status_url: str, repo_root: Path, *, allow_empty: bool = False) -> int:
    req = urllib.request.Request(status_url, headers={"User-Agent": "IPWhich-LiveSync/1.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()

    hits = scan_bytes(raw)
    bad = {k: v for k, v in hits.items() if v > 0}
    if bad:
        raise RuntimeError(f"sanitization_blocked:{json.dumps(bad, sort_keys=True)}")

    data = json.loads(raw.decode("utf-8"))
    if not allow_empty and not (data.get("merchants") or []):
        print("No live merchant telemetry yet; skipping snapshot write.", flush=True)
        return 0

    bj_day = datetime.now(UTC).astimezone(SHANGHAI_TZ).strftime("%Y-%m-%d")
    live_dir = repo_root / "live"
    daily_dir = live_dir / "daily"
    daily_dir.mkdir(parents=True, exist_ok=True)

    pretty = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    (live_dir / "latest.json").write_text(pretty, encoding="utf-8")
    (daily_dir / f"{bj_day}.json").write_text(pretty, encoding="utf-8")

    section = render_markdown_section(data)
    changed = update_readme(repo_root / "README.md", section)
    print(f"Synced live snapshot ({len(data.get('merchants') or [])} merchants, readme_updated={changed}).", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=DEFAULT_STATUS_URL)
    parser.add_argument("--repo-root", type=Path, default=SCRIPT_DIR.parent)
    parser.add_argument("--allow-empty", action="store_true")
    args = parser.parse_args()
    return sync_snapshot(args.url, args.repo_root.resolve(), allow_empty=args.allow_empty)


if __name__ == "__main__":
    raise SystemExit(main())
