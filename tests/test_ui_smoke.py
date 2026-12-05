"""Smoke test tampilan: setiap halaman dibuka oleh setiap peran yang berhak, tanpa error."""
from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="bdrs_ui_")
os.environ["SIMRS_DB_PATH"] = str(Path(_TMP) / "ui.db")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest  # noqa: E402

import bdrs_store as S  # noqa: E402

S.DB_PATH = Path(os.environ["SIMRS_DB_PATH"])
S.init_db(seed=True)

# Peta halaman yang sama dengan simrs.py (diimpor tanpa menjalankan aplikasi).
ALL = set(S.ROLES)
BDRS = {S.ROLE_PETUGAS, S.ROLE_KEPALA}
WARD = set(S.WARD_ROLES)
PAGE_ROLES = {
    "page_dashboard": ALL, "page_notifikasi": ALL, "page_penerimaan": BDRS, "page_pemeriksaan": BDRS,
    "page_inventori": BDRS | {S.ROLE_ADMIN}, "page_permintaan": BDRS | WARD | {S.ROLE_ADMIN},
    "page_sampel": BDRS | {S.ROLE_PERAWAT}, "page_crossmatch": BDRS, "page_distribusi": BDRS,
    "page_transfusi": WARD | BDRS, "page_pemusnahan": BDRS, "page_hemovigilans": BDRS | {S.ROLE_DOKTER, S.ROLE_PERAWAT},
    "page_pasokan": BDRS, "page_pmi_permintaan": {S.ROLE_PMI}, "page_pmi_manifest": {S.ROLE_PMI},
    "page_pmi_retur": {S.ROLE_PMI}, "page_scan": BDRS | {S.ROLE_ADMIN}, "page_tracking": BDRS | {S.ROLE_ADMIN},
    "page_laporan": BDRS | {S.ROLE_ADMIN}, "page_pengguna": {S.ROLE_ADMIN}, "page_audit": {S.ROLE_ADMIN, S.ROLE_KEPALA},
    "page_pengaturan": {S.ROLE_ADMIN, S.ROLE_KEPALA}, "page_profil": ALL,
}
USERS = {row["role"] + (row["service_unit"] or ""): S.public_user(row) for row in S.fetch_all("SELECT * FROM users")}

SCRIPT = """
import sys
sys.path.insert(0, {root!r})
import bdrs_store as S
from pathlib import Path
S.DB_PATH = Path({db!r})
import bdrs_ui as U
import bdrs_pages as P
U.inject_css()
P.{fn}()
"""


class PagesPerRole(unittest.TestCase):
    def test_every_page_renders_for_every_allowed_role(self):
        for user in USERS.values():
            for fn, roles in PAGE_ROLES.items():
                if user["role"] not in roles:
                    continue
                with self.subTest(user=user["username"], page=fn):
                    at = AppTest.from_string(SCRIPT.format(root=str(ROOT), db=str(S.DB_PATH), fn=fn), default_timeout=60)
                    at.session_state["user"] = user
                    at.run()
                    self.assertFalse(at.exception, [e.value for e in at.exception])

    def test_full_app_login_and_dashboard(self):
        at = AppTest.from_file(str(ROOT / "simrs.py"), default_timeout=90)
        at.run()
        self.assertFalse(at.exception)
        at.text_input(key="login_user").input("dimas")
        at.text_input(key="login_pass").input(S.DEMO_PASSWORD)
        at.button[0].click()
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(at.session_state["user"]["username"], "dimas")

    def test_full_app_each_role_dashboard(self):
        for user in USERS.values():
            with self.subTest(user=user["username"]):
                at = AppTest.from_file(str(ROOT / "simrs.py"), default_timeout=90)
                at.session_state["user"] = user
                at.session_state["last_active"] = time.time()
                at.run()
                self.assertFalse(at.exception, [e.value for e in at.exception])


if __name__ == "__main__":
    unittest.main()
