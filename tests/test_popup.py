"""Uji pop-up peringatan stok dan suhu."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="bdrs_popup_")
os.environ["SIMRS_DB_PATH"] = str(Path(_TMP) / "popup.db")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import bdrs_popup as PU  # noqa: E402
import bdrs_store as S  # noqa: E402
import bdrs_suhu as T  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

DB = Path(_TMP) / "popup.db"


def cards(at) -> int:
    """Jumlah kartu notifikasi pada halaman."""
    return sum(m.value.count('class="nf-card') for m in at.markdown)
SCRIPT = ("import sys; sys.path.insert(0, {root!r})\nfrom pathlib import Path\nimport bdrs_store as S\n"
          "S.DB_PATH = Path({db!r})\nimport bdrs_popup as PU\nPU.show_popups(st_user)\n")


class Popup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._previous = S.DB_PATH
        S.DB_PATH = DB
        S.init_db(seed=True)
        T.init_table()
        cls.users = {r["username"]: S.public_user(r) for r in S.fetch_all("SELECT * FROM users")}

    @classmethod
    def tearDownClass(cls):
        S.DB_PATH = cls._previous

    def test_out_of_range_temperature_creates_alert(self):
        T.record_temperature(self.users["dimas"], device="Platelet agitator", temperature=30, action_taken="Cek alat")
        texts = [a["text"] for a in PU.collect_alerts()]
        self.assertTrue(any("Platelet agitator di luar batas" in t for t in texts), texts)

    def test_normal_temperature_has_no_out_of_range_alert(self):
        T.record_temperature(self.users["hendra"], device="Blood bank refrigerator 2", temperature=4)
        texts = [a["text"] for a in PU.collect_alerts()]
        self.assertFalse(any("refrigerator 2 di luar batas" in t for t in texts), texts)

    def test_keys_are_unique(self):
        keys = [a["key"] for a in PU.collect_alerts()]
        self.assertEqual(len(keys), len(set(keys)))

    def test_popup_shown_once_per_session_and_only_for_allowed_roles(self):
        T.record_temperature(self.users["dimas"], device="Platelet agitator", temperature=31, action_taken="Cek alat")
        def run(username):
            script = SCRIPT.format(root=str(ROOT), db=str(DB)).replace("st_user", "st.session_state['user']")
            script = "import streamlit as st\n" + script
            at = AppTest.from_string(script, default_timeout=60)
            at.session_state["user"] = self.users[username]
            at.run()
            self.assertFalse(at.exception, [e.value for e in at.exception])
            first = cards(at)
            at.run()  # rerun di sesi yang sama: tidak boleh muncul lagi
            return first, cards(at)

        first, again = run("dimas")
        self.assertGreater(first, 0)
        self.assertEqual(again, 0)
        self.assertEqual(run("maya")[0], 0)     # perawat tidak dapat pop-up


class LimitWarning(unittest.TestCase):
    def test_levels(self):
        fridge = "Blood bank refrigerator 1"      # batas 2 - 6
        self.assertIsNone(T.limit_warning(fridge, 4))
        self.assertEqual(T.limit_warning(fridge, 6.0 - 0.3)[0], "warning")   # dekat batas atas
        self.assertEqual(T.limit_warning(fridge, 2.4)[0], "warning")         # dekat batas bawah
        self.assertEqual(T.limit_warning(fridge, 6.1)[0], "danger")
        self.assertEqual(T.limit_warning(fridge, 1.0)[0], "danger")
        freezer = "Freezer plasma −30 °C"        # batas <= -25, tidak ada batas bawah
        self.assertIsNone(T.limit_warning(freezer, -32))
        self.assertEqual(T.limit_warning(freezer, -25.2)[0], "warning")
        self.assertEqual(T.limit_warning(freezer, -20)[0], "danger")


class SavePopup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Popup.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        S.DB_PATH = cls._previous

    def test_saving_out_of_range_shows_warning_popup(self):
        script = ("import sys; sys.path.insert(0, %r)\nfrom pathlib import Path\nimport bdrs_store as S\n"
                  "S.DB_PATH = Path(%r)\nimport bdrs_suhu as T\nT.page_suhu()\n") % (str(ROOT), str(DB))
        at = AppTest.from_string(script, default_timeout=60)
        at.session_state["user"] = self.users["dimas"]
        at.run()
        at.number_input[0].set_value(8.0)
        at.text_area[0].set_value("Pintu ditutup rapat")
        at.button[0].click()
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertTrue(any("nf-danger" in m.value and "di luar batas" in m.value for m in at.markdown))


if __name__ == "__main__":
    unittest.main()
