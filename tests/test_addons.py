"""Uji add-on: halaman tambahan, aplikasi lengkap lewat simrs.py, sifat baca-saja, dan checklist.

File test lama tidak diubah. Kait add-on selalu dilepas setelah uji agar test lain berjalan pada aplikasi asli.
"""
from __future__ import annotations

import os
import contextlib
import sqlite3
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="bdrs_addon_")
DB = Path(_TMP) / "addon.db"
os.environ.setdefault("SIMRS_DB_PATH", str(DB))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

import addons  # noqa: E402
import bdrs_store as S  # noqa: E402
import bdrs_ui as U  # noqa: E402
from addons import checklist as C  # noqa: E402
from addons import pages as A  # noqa: E402

PAGE_SCRIPT = """
import sys
sys.path.insert(0, {root!r})
from pathlib import Path
import bdrs_store as S
S.DB_PATH = Path({db!r})
import bdrs_ui as U
import addons
from addons import pages as A
addons.install()
try:
    U.inject_css()
    A.{fn}()
finally:
    addons.uninstall()
"""

ORIGINAL_TABLES = ["blood_units", "unit_events", "blood_requests", "samples", "crossmatches", "distributions",
                   "transfusions", "reactions", "disposals", "examinations", "notifications", "users"]


def _counts() -> dict[str, int]:
    with contextlib.closing(sqlite3.connect(S.DB_PATH)) as connection:
        return {t: connection.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ORIGINAL_TABLES}


class AddonTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._previous = S.DB_PATH
        S.DB_PATH = DB
        S.init_db(seed=True)
        cls.users = {row["username"]: S.public_user(row) for row in S.fetch_all("SELECT * FROM users")}

    @classmethod
    def tearDownClass(cls):
        addons.uninstall()
        S.DB_PATH = cls._previous

    def tearDown(self):
        addons.uninstall()
        self.assertFalse(addons.is_installed())

    def _render(self, fn: str, user: dict) -> AppTest:
        at = AppTest.from_string(PAGE_SCRIPT.format(root=str(ROOT), db=str(DB), fn=fn), default_timeout=60)
        at.session_state["user"] = user
        at.session_state["ax_tour_seen"] = True
        at.run()
        return at

    def test_every_addon_page_renders_for_allowed_roles(self):
        for user in self.users.values():
            for key, _title, _icon, fn, _section, roles in A.ADDON_PAGES:
                if user["role"] not in roles:
                    continue
                with self.subTest(user=user["username"], page=key):
                    at = self._render(fn.__name__, user)
                    self.assertFalse(at.exception, [e.value for e in at.exception])

    def test_read_only_pages_do_not_write_original_tables(self):
        before = _counts()
        for fn in ("page_peta", "page_kalender", "page_analitik", "page_ringkasan", "page_monitor", "page_bantuan",
                   "page_tentang"):
            self.assertFalse(self._render(fn, self.users["dimas"]).exception)
        self.assertEqual(before, _counts())

    def test_ward_and_pmi_pages_read_only(self):
        before = _counts()
        for fn, user in (("page_papan", "maya"), ("page_papan", "arif"), ("page_papan", "ibs"), ("page_kebutuhan", "pmi")):
            with self.subTest(fn=fn, user=user):
                self.assertFalse(self._render(fn, self.users[user]).exception)
        self.assertEqual(before, _counts())

    def test_dark_mode_renders(self):
        at = AppTest.from_string(PAGE_SCRIPT.format(root=str(ROOT), db=str(DB), fn="page_peta"), default_timeout=60)
        at.session_state["user"] = self.users["dimas"]
        at.session_state["ax_tour_seen"] = True
        at.session_state["ax_dark"] = True
        at.run()
        self.assertFalse(at.exception)
        self.assertTrue(any("filter: invert(1)" in m.value for m in at.markdown))
        self.assertTrue(at.toggle(key="ax_dark_w").value)

    def test_full_app_with_addons_each_role(self):
        for user in self.users.values():
            with self.subTest(user=user["username"]):
                at = AppTest.from_file(str(ROOT / "simrs.py"), default_timeout=90)
                at.session_state["user"] = user
                at.session_state["last_active"] = time.time()
                at.run()
                self.assertFalse(at.exception, [e.value for e in at.exception])
                allowed = {k for k, *_rest, roles in A.ADDON_PAGES if user["role"] in roles}
                self.assertTrue(allowed.issubset(U.PAGES), allowed - set(U.PAGES))
                addons.uninstall()

    def test_full_app_login_shows_tour_once(self):
        at = AppTest.from_file(str(ROOT / "simrs.py"), default_timeout=90)
        at.run()
        self.assertFalse(at.exception)
        at.text_input(key="login_user").input("dimas")
        at.text_input(key="login_pass").input(S.DEMO_PASSWORD)
        at.button[0].click()
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertTrue(at.session_state["ax_tour_seen"])

    def test_install_and_uninstall_restore_originals(self):
        original_css, original_nav = U.inject_css, st.navigation
        addons.install()
        addons.install()  # dipanggil dua kali tetap aman
        self.assertIsNot(U.inject_css, original_css)
        addons.uninstall()
        self.assertIs(U.inject_css, original_css)
        self.assertIs(st.navigation, original_nav)

    def test_checklist_tick_rules(self):
        C.init_tables()
        task = C.items()[0]
        work_date, shift = C.current_shift()
        C.tick(self.users["dimas"], task["id"])
        self.assertIn(task["id"], C.done_map(work_date, shift))
        with self.assertRaises(S.WorkflowError):
            C.tick(self.users["sari"], task["id"])  # sudah dicentang di shift ini
        with self.assertRaises(S.WorkflowError):
            C.tick(self.users["maya"], C.items()[1]["id"])  # perawat tidak boleh
        with self.assertRaises(S.WorkflowError):
            C.add_item(self.users["dimas"], "Tugas baru dari petugas")  # hanya kepala
        C.add_item(self.users["hendra"], "Cek label QR kantong baru")
        with contextlib.closing(sqlite3.connect(S.DB_PATH)) as connection, self.assertRaises(sqlite3.DatabaseError):
            connection.execute("DELETE FROM addon_checklist_log")  # append-only

    def test_shift_boundaries(self):
        self.assertEqual(C.current_shift(datetime(2026, 12, 9, 6, 59)), (datetime(2026, 12, 8).date(), "Malam"))
        self.assertEqual(C.current_shift(datetime(2026, 12, 9, 7, 0))[1], "Pagi")
        self.assertEqual(C.current_shift(datetime(2026, 12, 9, 14, 30))[1], "Siang")
        self.assertEqual(C.current_shift(datetime(2026, 12, 9, 22, 0))[1], "Malam")


if __name__ == "__main__":
    unittest.main()
