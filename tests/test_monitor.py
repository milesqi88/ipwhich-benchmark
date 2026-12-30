#!/usr/bin/env python3
"""Offline unit tests for balanced cross-platform monitor.py and sync_live_snapshot.py."""

from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import monitor  # noqa: E402
import sync_live_snapshot  # noqa: E402


class MonitorTests(unittest.TestCase):
    def test_region_selection_skips_info_and_honors_prefer_regex(self) -> None:
        proxies = [
            {"name": "剩余流量：120GB", "type": "ss"},
            {"name": "🇭🇰 香港 01 机房", "type": "ss"},
            {"name": "🇭🇰 香港 02 原生家宽 ISP", "type": "ss"},
            {"name": "🇯🇵 日本 东京 01", "type": "ss"},
            {"name": "🇸🇬 新加坡 01", "type": "ss"},
            {"name": "🇺🇸 美国 硅谷 01", "type": "ss"},
        ]
        selected = monitor.select_region_proxies(
            proxies,
            ["HK", "JP", "SG", "US"],
            prefer_regex=r"家宽|ISP",
        )
        self.assertEqual([r for r, _ in selected], ["HK", "JP", "SG", "US"])
        self.assertEqual(selected[0][1]["name"], "🇭🇰 香港 02 原生家宽 ISP")

    def test_balanced_schedule_daily_cap_and_monthly_circuit_breaker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ledger = monitor.TrafficLedger(Path(tmp) / "ledger.sqlite")
            try:
                mojie_cfg = {
                    "merchant_id": "mojie",
                    "regions": ["HK", "JP", "SG", "US"],
                    "speed_hours": [21],
                    "payload_mb": 5,
                    "max_speed_runs_per_day": 1,
                    "monthly_budget_mb": 100,
                }
                # 10:15 Beijing (02:15 UTC) -> off-peak heartbeat
                dt_morning = datetime(2026, 12, 30, 2, 15, tzinfo=UTC)
                mode, note = monitor.decide_merchant_mode("auto", mojie_cfg, ledger, dt=dt_morning)
                self.assertEqual(mode, "heartbeat")
                self.assertEqual(note, "")

                # 21:15 Beijing (13:15 UTC) -> speed allowed
                dt_peak = datetime(2026, 12, 30, 13, 15, tzinfo=UTC)
                mode2, _ = monitor.decide_merchant_mode("auto", mojie_cfg, ledger, dt=dt_peak)
                self.assertEqual(mode2, "speed")

                # Record 1 speed run (20 MB) -> daily cap hit on second auto trigger same day
                ledger.record("mojie", "speed", 20 * 1024 * 1024, dt=dt_peak)
                mode3, _ = monitor.decide_merchant_mode("auto", mojie_cfg, ledger, dt=dt_peak)
                self.assertEqual(mode3, "heartbeat")

                # Next day after consuming 90 MB in the month -> hits 100 MB monthly circuit breaker
                dt_next = datetime(2026, 12, 31, 13, 15, tzinfo=UTC)
                ledger.record("mojie", "speed", 70 * 1024 * 1024, dt=dt_morning)
                mode4, note4 = monitor.decide_merchant_mode("auto", mojie_cfg, ledger, dt=dt_next)
                self.assertEqual(mode4, "heartbeat")
                self.assertIn("保护上限", note4)
            finally:
                ledger.close()

    def test_zero_leak_guard_blocks_ipv4_and_credentials(self) -> None:
        clean = {
            "probeId": "sh-2c2g",
            "probeLabel": "上海云探针 · sh-2c2g",
            "networkType": "cloud",
            "records": [{"merchantId": "tag", "status": "ok", "speedMbps": 92.5}],
        }
        monitor.assert_zero_leak(clean)

        bad_ip = {"probeId": "sh-2c2g", "records": [{"merchantId": "tag", "note": "exit 198.51.100.22"}]}
        with self.assertRaises(RuntimeError):
            monitor.assert_zero_leak(bad_ip)

        bad_cred = {"probeId": "sh-2c2g", "records": [{"merchantId": "tag", "note": "http://user:pass@example.com:8080"}]}
        with self.assertRaises(RuntimeError):
            monitor.assert_zero_leak(bad_cred)

    def test_sync_live_snapshot_renders_and_updates_readme(self) -> None:
        sample = {
            "generatedAt": "2026-12-30T15:10:00Z",
            "probes": [{"probeId": "sh-2c2g", "probeLabel": "上海云探针 · sh-2c2g", "networkLabel": "云探针"}],
            "summary": {"lastProbedAt": "2026-12-30T15:05:00Z"},
            "merchants": [
                {
                    "name": "TAG",
                    "status": "ok",
                    "eveningMedianMbps": 112.4,
                    "uptimePct": 100,
                    "netflixOk": 4,
                    "netflixTotal": 4,
                    "aiOk": 4,
                    "aiTotal": 4,
                    "purityMedian": 96,
                    "probeReadings": [{"probeLabel": "上海云探针 · sh-2c2g", "speedMbps": 112.4}],
                }
            ],
            "events": [
                {"occurredAt": "2026-12-30T13:15:00Z", "summary": "魔戒在「上海云探针」速度波动"}
            ],
        }
        md = sync_live_snapshot.render_markdown_section(sample)
        self.assertIn("**TAG**", md)
        self.assertIn("**112 Mbps**", md)
        self.assertIn("近期自动预警", md)

        with tempfile.TemporaryDirectory() as tmp:
            readme = Path(tmp) / "README.md"
            readme.write_text(
                f"Header\n{sync_live_snapshot.START_MARKER}\nold\n{sync_live_snapshot.END_MARKER}\nFooter\n",
                encoding="utf-8",
            )
            changed = sync_live_snapshot.update_readme(readme, md)
            self.assertTrue(changed)
            content = readme.read_text(encoding="utf-8")
            self.assertIn("**TAG**", content)
            self.assertIn("Footer", content)


if __name__ == "__main__":
    unittest.main()
