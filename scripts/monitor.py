#!/usr/bin/env python3
"""Cross-platform balanced multi-probe live monitor for IPWhich (/live/).

Supports Linux (sh-2c2g / Ubuntu) and Windows with zero Unix-only imports:
- Layered probing:
    * heartbeat: lightweight latency + Netflix + ChatGPT/Claude unlock (~0.5 MB/merchant)
    * speed: heartbeat + fixed-payload evening-peak download speed (default 10 MB, 5 MB for pay-as-you-go)
    * auto: runs speed only during configured Asia/Shanghai hours (default 20 & 22), heartbeat otherwise
- Per-merchant SQLite WAL monthly traffic circuit breaker & daily speed-run cap
- Local 127.0.0.1 ephemeral mihomo listeners (subscription mode) or direct proxy (static residential mode)
- Zero-IPv4 / zero-credential leak audit via scan_secrets before uploading to /api/live/ingest
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import socket
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import yaml

# Allow running directly via `python scripts/monitor.py` from repo root or scripts/
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scan_secrets import scan_bytes
from site_probes import (
    DEFAULT_UA,
    classify_ai_trace,
    is_netflix_title_available,
    NETFLIX_NON_ORIGINAL_URLS,
    NETFLIX_ORIGINAL_URL,
    wait_port,
)

SHANGHAI_TZ = timezone(timedelta(hours=8))
DEFAULT_INGEST_URL = "https://ipwhich.com/api/live/ingest"
DEFAULT_TOKEN_FILE = Path.home() / ".config" / "ipwhich" / "live_ingest_token"
DEFAULT_SPEED_HOURS = (20, 22)
DEFAULT_REGIONS = ("HK", "JP", "SG", "US")
DEFAULT_SUB_UA = "clash.meta/1.19.29"
DEFAULT_SUB_REFRESH_HOURS = 6.0

SKIP_KEYWORDS = (
    "剩余流量",
    "套餐到期",
    "过滤掉",
    "官网",
    "重置",
    "订阅",
    "到期",
    "客服",
    "网址",
    "通知",
    "公告",
    "更新",
    "防失联",
    "使用说明",
    "群组",
    "流量重置",
    "倍率",
    "维护",
)

REGION_ALIASES: dict[str, tuple[str, ...]] = {
    "HK": ("香港", "🇭🇰", "hong kong", "hongkong", "hk"),
    "JP": ("日本", "🇯🇵", "japan", "东京", "大阪", "tokyo", "osaka", "jp"),
    "SG": ("新加坡", "狮城", "獅城", "🇸🇬", "singapore", "sg"),
    "US": ("美国", "美國", "🇺🇸", "united states", "usa", "洛杉矶", "硅谷", "圣何塞", "西雅图", "纽约", "us"),
    "TW": ("台湾", "台灣", "🇹🇼", "taiwan", "台北", "tw"),
    "GB": ("英国", "英國", "🇬🇧", "united kingdom", "london", "uk", "gb"),
    "DE": ("德国", "德國", "🇩🇪", "germany", "法兰克福", "de"),
    "KR": ("韩国", "韓國", "🇰🇷", "korea", "首尔", "kr"),
}


def now_utc() -> datetime:
    return datetime.now(UTC)


def now_shanghai(dt: datetime | None = None) -> datetime:
    return (dt or now_utc()).astimezone(SHANGHAI_TZ)


def window_type_for(dt: datetime | None = None) -> str:
    bj = now_shanghai(dt)
    return "evening_peak" if 20 <= bj.hour < 23 else "off_peak"


def curl_bin() -> str:
    return shutil.which("curl.exe") or shutil.which("curl") or "curl"


def is_skip_node(name: str) -> bool:
    return any(k in (name or "") for k in SKIP_KEYWORDS)


def detect_region(name: str) -> str:
    text = (name or "").strip()
    if not text:
        return "UNKNOWN"
    lowered = text.lower()
    matched: set[str] = set()
    for code, aliases in REGION_ALIASES.items():
        for alias in aliases:
            if alias.isascii():
                if re.search(rf"(?<![a-z0-9]){re.escape(alias)}(?![a-z0-9])", lowered):
                    matched.add(code)
                    break
            elif alias in text:
                matched.add(code)
                break
    return next(iter(matched)) if len(matched) == 1 else "UNKNOWN"


def select_region_proxies(
    proxies: list[dict[str, Any]],
    target_regions: list[str],
    *,
    prefer_regex: str = "",
    exclude_regex: str = "",
    candidates_per_region: int = 1,
) -> list[tuple[str, dict[str, Any]]]:
    """Select up to `candidates_per_region` representative proxies per target region deterministically."""
    pref_re = re.compile(prefer_regex, re.I) if prefer_regex else None
    excl_re = re.compile(exclude_regex, re.I) if exclude_regex else None

    by_region: dict[str, list[dict[str, Any]]] = {r.upper(): [] for r in target_regions}
    valid_proxies: list[dict[str, Any]] = []
    for p in proxies:
        if not isinstance(p, dict):
            continue
        name = str(p.get("name", "")).strip()
        if not name or is_skip_node(name):
            continue
        if excl_re and excl_re.search(name):
            continue
        valid_proxies.append(p)
        reg = detect_region(name)
        if reg in by_region:
            by_region[reg].append(p)

    selected: list[tuple[str, dict[str, Any]]] = []
    limit = max(1, int(candidates_per_region))
    for reg in [r.upper() for r in target_regions]:
        candidates = by_region.get(reg) or []
        if not candidates:
            continue
        if pref_re:
            preferred = [c for c in candidates if pref_re.search(str(c.get("name", "")))]
            rest = [c for c in candidates if c not in preferred]
            candidates = preferred + rest
        for cand in candidates[:limit]:
            selected.append((reg, cand))
    # Single-node static residential subscriptions (e.g. ISP-named nodes without region token)
    if not selected and len(target_regions) == 1 and len(valid_proxies) == 1:
        selected.append((target_regions[0].upper(), valid_proxies[0]))
    return selected


def allocate_loopback_ports(count: int) -> list[int]:
    """Allocate `count` distinct free TCP ports bound strictly on 127.0.0.1."""
    socks: list[socket.socket] = []
    ports: list[int] = []
    try:
        for _ in range(count):
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind(("127.0.0.1", 0))
            ports.append(s.getsockname()[1])
            socks.append(s)
    finally:
        for s in socks:
            s.close()
    return ports


class TrafficLedger:
    """SQLite WAL ledger enforcing monthly MB circuit breaker and daily speed-run caps."""

    def __init__(self, db_path: Path) -> None:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(db_path, timeout=30)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(
            """
            CREATE TABLE IF NOT EXISTS usage_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                merchant_id TEXT NOT NULL,
                month TEXT NOT NULL,
                day TEXT NOT NULL,
                mode TEXT NOT NULL,
                bytes_used INTEGER NOT NULL,
                recorded_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_usage_merchant_month ON usage_log (merchant_id, month);
            CREATE INDEX IF NOT EXISTS idx_usage_merchant_day ON usage_log (merchant_id, day, mode);
            """
        )
        self.db.commit()

    def monthly_used_mb(self, merchant_id: str, month: str) -> float:
        row = self.db.execute(
            "SELECT COALESCE(SUM(bytes_used), 0) FROM usage_log WHERE merchant_id=? AND month=?",
            (merchant_id, month),
        ).fetchone()
        return round((row[0] or 0) / (1024 * 1024), 2)

    def daily_speed_runs(self, merchant_id: str, day: str) -> int:
        row = self.db.execute(
            "SELECT COUNT(*) FROM usage_log WHERE merchant_id=? AND day=? AND mode='speed'",
            (merchant_id, day),
        ).fetchone()
        return int(row[0] or 0)

    def record(self, merchant_id: str, mode: str, bytes_used: int, dt: datetime | None = None) -> None:
        bj = now_shanghai(dt)
        self.db.execute(
            "INSERT INTO usage_log (merchant_id, month, day, mode, bytes_used, recorded_at) VALUES (?, ?, ?, ?, ?, ?)",
            (merchant_id, bj.strftime("%Y-%m"), bj.strftime("%Y-%m-%d"), mode, int(max(0, bytes_used)), now_utc().isoformat()),
        )
        self.db.commit()

    def close(self) -> None:
        self.db.close()


def decide_merchant_mode(
    requested_mode: str,
    merchant_cfg: dict[str, Any],
    ledger: TrafficLedger,
    *,
    speed_hours: tuple[int, ...] = DEFAULT_SPEED_HOURS,
    dt: datetime | None = None,
) -> tuple[str, str]:
    """Decide effective mode ('speed' or 'heartbeat') and optional note."""
    if requested_mode == "heartbeat":
        return "heartbeat", ""

    bj = now_shanghai(dt)
    month = bj.strftime("%Y-%m")
    day = bj.strftime("%Y-%m-%d")
    merchant_id = str(merchant_cfg["merchant_id"])

    if requested_mode == "auto":
        allowed_hours = tuple(int(h) for h in merchant_cfg.get("speed_hours", speed_hours))
        if bj.hour not in allowed_hours:
            return "heartbeat", ""

    # Enforce daily speed-run cap and monthly MB circuit breaker
    max_runs = int(merchant_cfg.get("max_speed_runs_per_day", 2))
    used_runs = ledger.daily_speed_runs(merchant_id, day)
    if requested_mode == "auto" and used_runs >= max_runs:
        return "heartbeat", ""

    budget_mb = float(merchant_cfg.get("monthly_budget_mb", 3500))
    payload_mb = int(merchant_cfg.get("payload_mb", 10))
    regions_count = max(1, len(merchant_cfg.get("regions") or DEFAULT_REGIONS))
    projected_mb = payload_mb * regions_count + 1.0
    used_mb = ledger.monthly_used_mb(merchant_id, month)

    if budget_mb > 0 and (used_mb + projected_mb) > budget_mb:
        return "heartbeat", f"月流量已达保护上限({int(used_mb)}/{int(budget_mb)}MB)，仅心跳探测"

    return "speed", ""


def _curl_via_proxy(
    proxy_url: str | None,
    url: str,
    *,
    timeout: int = 12,
    retries: int = 1,
    write_meta: str = "\n__META__%{http_code}|%{time_starttransfer}|%{size_download}|%{speed_download}",
    discard_body: bool = False,
) -> tuple[int, int, int, float, str]:
    """Run curl using stdin config file (never puts proxy credentials into argv)."""
    cfg_lines = [
        f'user-agent = "{DEFAULT_UA}"',
        f"max-time = {int(timeout)}",
        "silent",
        "show-error",
        "location",
    ]
    if proxy_url:
        escaped = proxy_url.replace("\\", "\\\\").replace('"', '\\"')
        cfg_lines.append(f'proxy = "{escaped}"')
    if discard_body:
        cfg_lines.append(f'output = "{os.devnull}"')
    cfg_lines.append(f'url = "{url}"')
    cfg_text = "\n".join(cfg_lines) + "\n"

    for attempt in range(retries + 1):
        proc = subprocess.run(
            [curl_bin(), "-K", "-", "-w", write_meta],
            input=cfg_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        out = proc.stdout or ""
        if "__META__" in out:
            body, meta = out.rsplit("__META__", 1)
            parts = meta.strip().split("|")
            code = int(parts[0]) if parts and parts[0].isdigit() else 0
            ttfb_ms = round(float(parts[1]) * 1000) if len(parts) > 1 and parts[1] else 0
            size_bytes = int(float(parts[2])) if len(parts) > 2 and parts[2] else 0
            speed_bps = float(parts[3]) if len(parts) > 3 and parts[3] else 0.0
            if code > 0:
                return code, ttfb_ms, size_bytes, speed_bps, body
        if attempt < retries:
            time.sleep(0.6)
    return 0, 0, 0, 0.0, ""


def probe_node_heartbeat(proxy_url: str, region: str) -> dict[str, Any]:
    """Lightweight reachability + TTFB + Netflix + ChatGPT/Claude unlock check with fast-fail."""
    bytes_total = 0

    # 1) Fast reachability & ChatGPT edge trace first (avoids 90s wasted on dead nodes)
    gpt_code, gpt_ms, gpt_sz, _, gpt_body = _curl_via_proxy(
        proxy_url, "https://chatgpt.com/cdn-cgi/trace", timeout=8, retries=0
    )
    bytes_total += gpt_sz
    gpt = classify_ai_trace(gpt_code, gpt_ms, gpt_body, region)

    # Fast-fail if first probe timed out completely: verify once with Claude trace before bailing
    cl_code, cl_ms, cl_sz, _, cl_body = _curl_via_proxy(
        proxy_url, "https://claude.ai/cdn-cgi/trace", timeout=8, retries=0
    )
    bytes_total += cl_sz
    cl = classify_ai_trace(cl_code, cl_ms, cl_body, region)

    if gpt_code == 0 and cl_code == 0:
        return {
            "region": region,
            "reachable": False,
            "latency_ms": None,
            "netflix_ok": False,
            "netflix_tier": "fail",
            "ai_ok": False,
            "bytes_used": bytes_total,
        }

    # 2) Netflix unlock check (only run once node is confirmed reachable)
    nf_ok = False
    nf_tier = "fail"
    nf_ttfb = 0
    for nf_url in NETFLIX_NON_ORIGINAL_URLS:
        code, ms, sz, _, body = _curl_via_proxy(proxy_url, nf_url, timeout=10, retries=0)
        bytes_total += sz
        if ms > 0 and nf_ttfb == 0:
            nf_ttfb = ms
        if is_netflix_title_available(code, body):
            nf_ok = True
            nf_tier = "full"
            break
        if code == 403:
            nf_tier = "blocked"
            break
    if not nf_ok and nf_tier != "blocked":
        code0, ms0, sz0, _, body0 = _curl_via_proxy(proxy_url, NETFLIX_ORIGINAL_URL, timeout=10, retries=0)
        bytes_total += sz0
        if ms0 > 0 and nf_ttfb == 0:
            nf_ttfb = ms0
        if is_netflix_title_available(code0, body0):
            nf_tier = "originals"

    reachable = any(x > 0 for x in (nf_ttfb, gpt_ms, cl_ms))
    latencies = [x for x in (gpt_ms, cl_ms, nf_ttfb) if x > 0]
    # Align with ipwhich site口径: ChatGPT edge region check is primary; fallback to Claude only if ChatGPT errored (not region_blocked)
    if gpt["status"] == "ok":
        ai_ok = True
    elif gpt["status"] == "region_blocked":
        ai_ok = False
    else:
        ai_ok = cl["status"] == "ok"

    return {
        "region": region,
        "reachable": reachable,
        "latency_ms": round(statistics.median(latencies)) if latencies else None,
        "netflix_ok": nf_ok,
        "netflix_tier": nf_tier,
        "ai_ok": ai_ok,
        "bytes_used": bytes_total,
    }


def probe_node_speed(proxy_url: str | None, payload_mb: int = 10, timeout: int = 35) -> tuple[float | None, int]:
    """Run fixed-payload Cloudflare download speed test; returns (Mbps, bytes_used)."""
    target_bytes = int(payload_mb) * 1_000_000
    url = f"https://speed.cloudflare.com/__down?bytes={target_bytes}"
    code, _, size_bytes, speed_bps, _ = _curl_via_proxy(
        proxy_url, url, timeout=timeout, retries=0, discard_body=True
    )
    # Reject truncated/HTML error 200 responses (< 80% of expected binary payload)
    if code == 200 and size_bytes >= int(target_bytes * 0.8) and speed_bps > 0:
        mbps = round((speed_bps * 8.0) / 1_000_000.0, 1)
        return mbps, size_bytes
    return None, size_bytes


def resolve_subscription_url(merchant_cfg: dict[str, Any], base_dir: Path) -> str:
    """Resolve optional private subscription URL from env var or 0600 local file (never logged)."""
    env_name = str(merchant_cfg.get("subscription_url_env") or "").strip()
    if env_name:
        val = os.environ.get(env_name, "").strip()
        if val:
            return val
    url_file = str(merchant_cfg.get("subscription_url_file") or "").strip()
    if url_file:
        p = Path(url_file).expanduser()
        if not p.is_absolute():
            p = (base_dir / p).resolve()
        if p.exists():
            return p.read_text(encoding="utf-8").strip()
    return ""


def subscription_needs_refresh(
    sub_path: Path,
    refresh_hours: float = DEFAULT_SUB_REFRESH_HOURS,
    *,
    now_ts: float | None = None,
) -> bool:
    """Return True if subscription snapshot is missing, empty, or older than refresh_hours."""
    if not sub_path.exists():
        return True
    try:
        st = sub_path.stat()
    except OSError:
        return True
    if st.st_size <= 0:
        return True
    if refresh_hours <= 0:
        return False
    now_val = time.time() if now_ts is None else now_ts
    return (now_val - st.st_mtime) >= (float(refresh_hours) * 3600.0)


def refresh_subscription_file(
    sub_path: Path,
    sub_url: str,
    *,
    user_agent: str = DEFAULT_SUB_UA,
    timeout: int = 20,
) -> tuple[bool, str]:
    """Download and atomically replace a Mihomo/Clash YAML subscription snapshot without logging URLs."""
    req = urllib.request.Request(
        sub_url,
        method="GET",
        headers={
            "User-Agent": user_agent or DEFAULT_SUB_UA,
            "Accept": "*/*",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_bytes = resp.read()
    except urllib.error.HTTPError as exc:
        return False, f"http_{exc.code}"
    except Exception as exc:
        return False, f"fetch_error:{type(exc).__name__}"

    try:
        text = raw_bytes.decode("utf-8", errors="strict")
        parsed = yaml.safe_load(text)
    except Exception as exc:
        return False, f"invalid_yaml:{type(exc).__name__}"

    if not isinstance(parsed, dict):
        return False, "invalid_yaml:root_not_mapping"
    proxies = parsed.get("proxies")
    if not isinstance(proxies, list):
        return False, "invalid_yaml:missing_proxies"
    valid_count = sum(
        1 for p in proxies if isinstance(p, dict) and str(p.get("name") or "").strip() and str(p.get("server") or "").strip()
    )
    if valid_count == 0:
        return False, "invalid_yaml:empty_proxies"

    sub_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{sub_path.name}.", suffix=".tmp", dir=str(sub_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw_bytes)
        try:
            os.chmod(tmp_path, 0o600)
        except OSError:
            pass
        os.replace(tmp_path, sub_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass

    return True, f"ok:{valid_count}"


def _run_subscription_probe_pass(
    proxies: list[dict[str, Any]],
    *,
    merchant_id: str,
    merchant_cfg: dict[str, Any],
    target_regions: list[str],
    effective_mode: str,
    payload_mb: int,
    mihomo_bin: Path,
) -> tuple[list[dict[str, Any]], dict[str, float], int]:
    """Run one Mihomo heartbeat (+ optional speed) pass over up to 3 candidates per region."""
    selected = select_region_proxies(
        proxies,
        target_regions,
        prefer_regex=str(merchant_cfg.get("prefer_regex", "")),
        exclude_regex=str(merchant_cfg.get("exclude_regex", "")),
        candidates_per_region=3,
    )
    if not selected:
        raise RuntimeError(f"no_matching_region_nodes:{merchant_id}")

    ports = allocate_loopback_ports(len(selected))
    listeners = []
    selected_proxies = []
    grouped_ports: dict[str, list[int]] = {}
    for idx, ((reg, p), port) in enumerate(zip(selected, ports)):
        p_copy = dict(p)
        selected_proxies.append(p_copy)
        listeners.append(
            {
                "name": f"in-{reg.lower()}-{idx}-{port}",
                "type": "mixed",
                "listen": "127.0.0.1",
                "port": port,
                "proxy": p_copy["name"],
            }
        )
        grouped_ports.setdefault(reg, []).append(port)

    mihomo_cfg = {
        "log-level": "silent",
        "allow-lan": False,
        "mode": "rule",
        "ipv6": False,
        "listeners": listeners,
        "proxies": selected_proxies,
        "rules": ["MATCH,DIRECT"],
    }

    node_results: list[dict[str, Any]] = []
    region_speeds: dict[str, float] = {}
    pass_bytes = 0

    with tempfile.TemporaryDirectory(prefix=f"ipw-{merchant_id}-") as tmp:
        tmp_dir = Path(tmp)
        cfg_path = tmp_dir / "config.yaml"
        cfg_path.write_text(yaml.safe_dump(mihomo_cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
        proc = subprocess.Popen(
            [str(mihomo_bin), "-d", str(tmp_dir), "-f", str(cfg_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            if not wait_port(ports[0], timeout=18.0):
                raise RuntimeError(f"mihomo_start_timeout:{merchant_id}")
            time.sleep(1.5)
            for reg, reg_ports in grouped_ports.items():
                best_hb = None
                best_port = None
                for port in reg_ports:
                    proxy_url = f"http://127.0.0.1:{port}"
                    hb = probe_node_heartbeat(proxy_url, reg)
                    pass_bytes += hb["bytes_used"]
                    best_hb = hb
                    if hb["reachable"]:
                        best_port = port
                        break
                if best_hb is not None:
                    node_results.append(best_hb)
                if effective_mode == "speed" and best_port is not None:
                    mbps, spd_bytes = probe_node_speed(f"http://127.0.0.1:{best_port}", payload_mb=payload_mb)
                    pass_bytes += spd_bytes
                    if mbps is not None:
                        region_speeds[reg] = mbps
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=4)

    return node_results, region_speeds, pass_bytes


def probe_merchant(
    merchant_cfg: dict[str, Any],
    *,
    effective_mode: str,
    note: str,
    mihomo_bin: Path,
    control_mbps: float | None,
    base_dir: Path,
) -> tuple[dict[str, Any], int]:
    """Execute probes for one merchant and return (sanitized_record, total_bytes_used)."""
    merchant_id = str(merchant_cfg["merchant_id"]).strip().lower()
    sample_plan = str(merchant_cfg.get("sample_plan", "")).strip()
    payload_mb = int(merchant_cfg.get("payload_mb", 10))
    mode = str(merchant_cfg.get("mode", "subscription")).strip().lower()
    target_regions = [str(r).upper() for r in (merchant_cfg.get("regions") or DEFAULT_REGIONS)]

    node_results: list[dict[str, Any]] = []
    region_speeds: dict[str, float] = {}
    total_bytes = 0

    if mode == "proxy":
        proxy_url = ""
        if merchant_cfg.get("proxy_env"):
            proxy_url = os.environ.get(str(merchant_cfg["proxy_env"]), "").strip()
        elif merchant_cfg.get("proxy_file"):
            pf = (base_dir / str(merchant_cfg["proxy_file"])).expanduser()
            if pf.exists():
                proxy_url = pf.read_text(encoding="utf-8").strip()
        if not proxy_url:
            raise RuntimeError(f"missing_proxy_url_for:{merchant_id}")

        reg = target_regions[0] if target_regions else "US"
        hb = probe_node_heartbeat(proxy_url, reg)
        total_bytes += hb["bytes_used"]
        node_results.append(hb)
        if effective_mode == "speed" and hb["reachable"]:
            mbps, spd_bytes = probe_node_speed(proxy_url, payload_mb=payload_mb)
            total_bytes += spd_bytes
            if mbps is not None:
                region_speeds[reg] = mbps
    else:
        sub_path = (base_dir / str(merchant_cfg["subscription_file"])).expanduser()
        sub_url = resolve_subscription_url(merchant_cfg, base_dir)
        refresh_hours = float(merchant_cfg.get("subscription_refresh_hours", DEFAULT_SUB_REFRESH_HOURS))
        sub_ua = str(merchant_cfg.get("subscription_user_agent") or DEFAULT_SUB_UA).strip()
        refreshed_this_run = False

        if sub_url and subscription_needs_refresh(sub_path, refresh_hours):
            ok, msg = refresh_subscription_file(sub_path, sub_url, user_agent=sub_ua)
            refreshed_this_run = ok
            print(f"[sub-refresh] {merchant_id}: {msg}", flush=True)

        if not sub_path.exists():
            raise RuntimeError(f"missing_subscription_file:{merchant_id}")

        raw_cfg = yaml.safe_load(sub_path.read_text(encoding="utf-8")) or {}
        proxies = raw_cfg.get("proxies") or []
        node_results, region_speeds, pass_bytes = _run_subscription_probe_pass(
            proxies,
            merchant_id=merchant_id,
            merchant_cfg=merchant_cfg,
            target_regions=target_regions,
            effective_mode=effective_mode,
            payload_mb=payload_mb,
            mihomo_bin=mihomo_bin,
        )
        total_bytes += pass_bytes

        # Emergency single retry: if all regions failed and we have a refresh URL, pull fresh subscription once
        if sum(1 for r in node_results if r["reachable"]) == 0 and sub_url and not refreshed_this_run:
            ok, msg = refresh_subscription_file(sub_path, sub_url, user_agent=sub_ua)
            print(f"[sub-emergency-refresh] {merchant_id}: {msg}", flush=True)
            if ok:
                raw_cfg = yaml.safe_load(sub_path.read_text(encoding="utf-8")) or {}
                proxies = raw_cfg.get("proxies") or []
                node_results, region_speeds, retry_bytes = _run_subscription_probe_pass(
                    proxies,
                    merchant_id=merchant_id,
                    merchant_cfg=merchant_cfg,
                    target_regions=target_regions,
                    effective_mode=effective_mode,
                    payload_mb=payload_mb,
                    mihomo_bin=mihomo_bin,
                )
                total_bytes += retry_bytes

    total_nodes = len(node_results)
    reachable_nodes = sum(1 for r in node_results if r["reachable"])
    nf_ok = sum(1 for r in node_results if r["netflix_ok"])
    ai_ok = sum(1 for r in node_results if r["ai_ok"])
    latencies = [r["latency_ms"] for r in node_results if r["latency_ms"] is not None]
    latency_ms = round(statistics.median(latencies)) if latencies else None

    speed_vals = list(region_speeds.values())
    speed_mbps = round(statistics.median(speed_vals), 1) if speed_vals else None

    if reachable_nodes == 0:
        status = "down"
    elif (speed_mbps is not None and speed_mbps < 25) or reachable_nodes < total_nodes or (total_nodes > 0 and ai_ok == 0):
        status = "degraded"
    else:
        status = "ok"

    record: dict[str, Any] = {
        "merchantId": merchant_id,
        "samplePlan": sample_plan,
        "probedAt": now_utc().isoformat(),
        "windowType": window_type_for(),
        "status": status,
        "speedMbps": speed_mbps,
        "regionSpeeds": region_speeds,
        "latencyMs": latency_ms,
        "controlMbps": control_mbps,
        "netflixOk": nf_ok,
        "netflixTotal": total_nodes,
        "aiOk": ai_ok,
        "aiTotal": total_nodes,
        "payloadMb": payload_mb if effective_mode == "speed" else 1,
        "note": note,
    }
    if merchant_cfg.get("purity_baseline") is not None:
        record["purityMedian"] = float(merchant_cfg["purity_baseline"])

    return record, total_bytes


def assert_zero_leak(payload: dict[str, Any]) -> None:
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    hits = scan_bytes(raw)
    bad = {k: v for k, v in hits.items() if v > 0}
    if bad:
        raise RuntimeError(f"sanitization_blocked:{json.dumps(bad, sort_keys=True)}")


def post_ingest(ingest_url: str, token: str, payload: dict[str, Any], timeout: int = 20) -> dict[str, Any]:
    assert_zero_leak(payload)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        ingest_url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "User-Agent": "IPWhich-LiveMonitor/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def load_token(token_file: Path | None) -> str:
    env_tok = os.environ.get("LIVE_INGEST_TOKEN", "").strip()
    if env_tok:
        return env_tok
    tf = token_file or DEFAULT_TOKEN_FILE
    if tf.exists():
        return tf.read_text(encoding="utf-8").strip()
    return ""


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="IPWhich balanced cross-platform multi-probe monitor.")
    parser.add_argument("--config", type=Path, required=True, help="Path to local monitor.yaml (never commit to git)")
    parser.add_argument(
        "--mode",
        choices=("auto", "heartbeat", "speed"),
        default="auto",
        help="auto (speed on configured Beijing hours, heartbeat otherwise), heartbeat, or speed",
    )
    parser.add_argument("--dry-run", action="store_true", help="Print sanitized payload without uploading to /api/live/ingest")
    parser.add_argument("--token-file", type=Path, default=None, help="Path to LIVE_INGEST_TOKEN file")
    parser.add_argument("--merchant", action="append", default=[], help="Optional filter to run specific merchant_id(s)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    cfg_path = args.config.expanduser().resolve()
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8")) or {}
    base_dir = cfg_path.parent

    probe_id = str(cfg["probe_id"]).strip().lower()
    probe_label = str(cfg.get("probe_label", probe_id)).strip()
    network_type = str(cfg.get("network_type", "cloud")).strip().lower()
    ingest_url = str(cfg.get("ingest_url", DEFAULT_INGEST_URL)).strip()
    speed_hours = tuple(int(h) for h in cfg.get("speed_hours", DEFAULT_SPEED_HOURS))
    mihomo_bin = Path(str(cfg.get("mihomo_bin", Path.home() / ".local" / "bin" / "mihomo"))).expanduser()
    ledger_path = (base_dir / str(cfg.get("ledger_path", "state/traffic_ledger.sqlite"))).expanduser()
    token_file = args.token_file or (Path(str(cfg["token_file"])).expanduser() if cfg.get("token_file") else DEFAULT_TOKEN_FILE)

    merchants_cfg = cfg.get("merchants") or []
    if args.merchant:
        wanted = {m.strip().lower() for m in args.merchant}
        merchants_cfg = [m for m in merchants_cfg if str(m.get("merchant_id", "")).lower() in wanted]

    ledger = TrafficLedger(ledger_path)
    records: list[dict[str, Any]] = []
    control_mbps: float | None = None

    try:
        # Decide mode per merchant upfront so we only run control speed test if at least one merchant runs speed
        plan_list: list[tuple[dict[str, Any], str, str]] = []
        any_speed = False
        for m_cfg in merchants_cfg:
            if not m_cfg.get("enabled", True):
                continue
            eff_mode, note = decide_merchant_mode(args.mode, m_cfg, ledger, speed_hours=speed_hours)
            if eff_mode == "speed":
                any_speed = True
            plan_list.append((m_cfg, eff_mode, note))

        if any_speed:
            control_mbps, _ = probe_node_speed(None, payload_mb=5, timeout=25)
            print(f"[control] direct_mbps={control_mbps}", flush=True)

        for m_cfg, eff_mode, note in plan_list:
            mid = str(m_cfg["merchant_id"])
            try:
                rec, bytes_used = probe_merchant(
                    m_cfg,
                    effective_mode=eff_mode,
                    note=note,
                    mihomo_bin=mihomo_bin,
                    control_mbps=control_mbps,
                    base_dir=base_dir,
                )
                ledger.record(mid, eff_mode, bytes_used)
                records.append(rec)
                print(
                    f"[{mid:8s}] mode={eff_mode:9s} status={rec['status']:8s} "
                    f"speed={str(rec['speedMbps']):>6s} Mbps lat={str(rec['latencyMs']):>4s}ms "
                    f"NF={rec['netflixOk']}/{rec['netflixTotal']} AI={rec['aiOk']}/{rec['aiTotal']} "
                    f"used={bytes_used / (1024 * 1024):.1f}MB",
                    flush=True,
                )
            except Exception as exc:
                print(f"[{mid:8s}] ERROR: {exc}", file=sys.stderr, flush=True)
    finally:
        ledger.close()

    if not records:
        print("No probe records produced; skipping upload.", flush=True)
        return 1

    payload = {
        "probeId": probe_id,
        "probeLabel": probe_label,
        "networkType": network_type,
        "controlMbps": control_mbps,
        "records": records,
    }
    assert_zero_leak(payload)

    if args.dry_run:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    token = load_token(token_file)
    if not token:
        print("Missing LIVE_INGEST_TOKEN (set env or --token-file).", file=sys.stderr)
        return 2

    try:
        res = post_ingest(ingest_url, token, payload)
        print(f"[upload] ok={res.get('ok')} inserted={res.get('inserted')} events={res.get('eventsCreated')}", flush=True)
        return 0
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        print(f"[upload] HTTP {exc.code}: {body}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
