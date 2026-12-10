"""Uji tampilan notifikasi (bdrs_notif) dan jam WIB."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

_TMP = tempfile.mkdtemp(prefix="bdrs_notif_")
os.environ["SIMRS_DB_PATH"] = str(Path(_TMP) / "notif.db")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bdrs_notif as N  # noqa: E402
import bdrs_store as S  # noqa: E402
from bdrs_ui import fmt_dt  # noqa: E402


class Html(unittest.TestCase):
    def test_levels_and_empty(self):
        html = N.build_html([{"level": "danger", "text": "a"}, {"level": "warning", "text": "b"},
                             {"level": "info", "text": "c"}, {"level": "aneh", "text": "d"}])
        for name in ("nf-danger", "nf-warning", "nf-info"):
            self.assertIn(name, html)
        self.assertEqual(html.count('class="nf-card'), 4)       # level tak dikenal tetap tampil sebagai info
        self.assertNotIn("aneh\"", html.split("<style>")[0])

    def test_text_is_escaped(self):
        html = N.build_html([{"level": "danger", "tag": "<b>x</b>", "text": "<script>alert(1)</script>"}])
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_danger_stays_longer_than_warning(self):
        self.assertGreater(N.LEVELS["danger"]["life"], N.LEVELS["warning"]["life"])


class Clock(unittest.TestCase):
    """Jam harus selalu WIB, apa pun zona waktu server."""

    def test_now_is_wib_for_any_server_zone_simulated(self):
        """Berjalan di semua OS: jam server dipalsukan lewat datetime di bdrs_store."""
        instant = datetime(2026, 12, 10, 8, 0, tzinfo=ZoneInfo("UTC"))   # = 15.00 WIB
        for zone in ("UTC", "America/New_York", "Pacific/Honolulu", "Asia/Jakarta"):
            server = ZoneInfo(zone)

            class FakeDatetime(datetime):
                @classmethod
                def now(cls, tz=None):
                    # Tanpa tz: jam lokal server (naive). Dengan tz: jam di zona yang diminta.
                    return instant.astimezone(tz) if tz else instant.astimezone(server).replace(tzinfo=None)

            with mock.patch.object(S, "datetime", FakeDatetime):
                self.assertEqual(S.now(), datetime(2026, 12, 10, 15, 0), zone)

    @unittest.skipUnless(hasattr(time, "tzset"), "time.tzset() hanya ada di Linux/macOS")
    def test_now_is_wib_even_if_server_is_utc_or_elsewhere(self):
        original = os.environ.get("TZ")
        try:
            for zone in ("UTC", "America/New_York", "Pacific/Honolulu"):
                os.environ["TZ"] = zone
                time.tzset()
                expected = datetime.now(ZoneInfo("Asia/Jakarta")).replace(tzinfo=None)
                self.assertLess(abs((S.now() - expected).total_seconds()), 3, zone)
        finally:
            if original is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = original
            time.tzset()

    def test_card_shows_wib_time_of_the_frozen_clock(self):
        moment = datetime(2026, 12, 10, 15, 28)
        with S.frozen_clock(moment):
            html = N.build_html([{"level": "danger", "text": "x"}])
        self.assertIn(f"{fmt_dt(moment)} WIB", html)
        self.assertIn("10 Des 2026 15.28 WIB", html)


if __name__ == "__main__":
    unittest.main()
