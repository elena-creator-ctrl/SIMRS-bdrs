"""Uji fitur tambahan: perkiraan stok habis dan pencatatan suhu."""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="bdrs_new_")
os.environ["SIMRS_DB_PATH"] = str(Path(_TMP) / "new.db")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import bdrs_perkiraan as F  # noqa: E402
import bdrs_store as S  # noqa: E402
import bdrs_suhu as T  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

# Modul tes lain memakai bdrs_store yang sama, jadi database diarahkan ulang di setiap kelas.
DB = Path(_TMP) / "new.db"


class _OwnDatabase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._previous = S.DB_PATH
        S.DB_PATH = DB
        S.init_db(seed=True)
        cls.users = {row["username"]: S.public_user(row) for row in S.fetch_all("SELECT * FROM users")}

    @classmethod
    def tearDownClass(cls):
        S.DB_PATH = cls._previous


class Forecast(_OwnDatabase):
    def test_status_labels(self):
        self.assertEqual(F.stock_status(0, 5, 0.0), "Habis")
        self.assertEqual(F.stock_status(8, 1, None), "Data kurang")
        self.assertEqual(F.stock_status(4, 28, 2.0), "Kritis")
        self.assertEqual(F.stock_status(12, 28, 5.0), "Waspada")
        self.assertEqual(F.stock_status(40, 28, 20.0), "Aman")

    def test_numbers_match_database(self):
        rows, days = F.stock_forecast(14)
        stock = {row["Golongan"]: row for row in S.stock_matrix()}
        self.assertTrue(rows)
        for row in rows:
            self.assertEqual(row["available"], stock[row["group"]][row["component"]])
            if row["days_cover"] is not None:
                self.assertAlmostEqual(row["days_cover"], row["available"] / (row["used"] / days), delta=0.05)

    def test_read_only(self):
        before = S.fetch_all("SELECT unit_id, status FROM blood_units ORDER BY unit_id")
        F.stock_forecast(30)
        self.assertEqual(before, S.fetch_all("SELECT unit_id, status FROM blood_units ORDER BY unit_id"))


class Temperature(_OwnDatabase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        T.init_table()
        T.init_table()  # dipanggil dua kali harus tetap aman

    def count(self):
        return S.fetch_one("SELECT COUNT(*) AS n FROM suhu_log")["n"]

    def test_limits(self):
        fridge, freezer = "Blood bank refrigerator 1", "Freezer plasma −30 °C"
        for value, expected in [(2, T.NORMAL), (6, T.NORMAL), (1.9, T.OUT_OF_RANGE), (6.1, T.OUT_OF_RANGE)]:
            self.assertEqual(T.temperature_status(fridge, value), expected, value)
        self.assertEqual(T.temperature_status(freezer, -30), T.NORMAL)
        self.assertEqual(T.temperature_status(freezer, -20), T.OUT_OF_RANGE)

    def test_out_of_range_needs_action_and_notifies(self):
        dimas, before = self.users["dimas"], self.count()
        with self.assertRaises(S.WorkflowError):
            T.record_temperature(dimas, device="Platelet agitator", temperature=30)
        self.assertEqual(self.count(), before)
        status = T.record_temperature(dimas, device="Platelet agitator", temperature=30, action_taken="Pindahkan TC")
        self.assertEqual(status, T.OUT_OF_RANGE)
        self.assertTrue(S.notifications_for(dimas, kind="Suhu"))

    def test_invalid_input_and_access(self):
        for value in (None, float("nan"), 500.0):
            with self.assertRaises(S.WorkflowError):
                T.record_temperature(self.users["dimas"], device="Platelet agitator", temperature=value)
        with self.assertRaises(S.WorkflowError):
            T.record_temperature(self.users["admin"], device="Platelet agitator", temperature=22)

    def test_log_is_append_only(self):
        T.record_temperature(self.users["hendra"], device="Blood bank refrigerator 2", temperature=4)
        for sql in ("UPDATE suhu_log SET temperature = 0", "DELETE FROM suhu_log"):
            with self.assertRaises(sqlite3.DatabaseError):
                with S.connect_db() as connection:
                    connection.execute(sql)

    def test_pages_render_and_form_saves(self):
        script = (f"import sys; sys.path.insert(0, {str(ROOT)!r})\n"
                  "from pathlib import Path\nimport bdrs_store as S\n"
                  f"S.DB_PATH = Path({str(DB)!r})\n"
                  "import bdrs_perkiraan as F\nimport bdrs_suhu as T\n")
        for name in ("dimas", "hendra", "admin"):
            for call in ("F.page_perkiraan()", "T.page_suhu()"):
                with self.subTest(user=name, page=call):
                    at = AppTest.from_string(script + call, default_timeout=60)
                    at.session_state["user"] = self.users[name]
                    at.run()
                    self.assertFalse(at.exception, [e.value for e in at.exception])
        at = AppTest.from_string(script + "T.page_suhu()", default_timeout=60)
        at.session_state["user"] = self.users["dimas"]
        at.run()
        before = self.count()
        at.number_input[0].set_value(4.0)
        at.button[0].click()
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(self.count(), before + 1)


if __name__ == "__main__":
    unittest.main()
