"""Uji alur kerja backend (TC-01 s/d TC-12). Jalankan: python -m unittest discover -s tests -v"""
from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="bdrs_test_")
os.environ["SIMRS_DB_PATH"] = str(Path(_TMP) / "workflow.db")

import bdrs_store as S  # noqa: E402

S.DB_PATH = Path(os.environ["SIMRS_DB_PATH"])
S.init_db(seed=False)
USERS = {row["username"]: S.public_user(row) for row in S.fetch_all("SELECT * FROM users")}
ALL_OK = {item: True for item in S.EXAM_CHECKLIST}
VITALS = {"Tekanan darah": "120/80", "Nadi (x/menit)": "84", "Suhu (°C)": "36,7", "Respirasi (x/menit)": "18"}
_bag = iter(range(100000, 999999))


def bags(n: int) -> list[str]:
    return [f"T{next(_bag)}" for _ in range(n)]


def receive(n: int = 1, group: str = "O+", component: str = "PRC", expiry_days: int = 20, **extra) -> list[str]:
    return S.receive_units(USERS["dimas"], supplier=S.SUPPLIERS[0], bag_numbers=bags(n), abo=group[:-1], rhesus=group[-1],
                           component=component, volume_ml=250, collection_date=S.today() - timedelta(days=3),
                           received_date=S.today(), expiry_date=S.today() + timedelta(days=expiry_days), visual_ok=True,
                           **extra)


def stock(n: int = 1, group: str = "O+", expiry_days: int = 20) -> list[str]:
    ids = receive(n, group, expiry_days=expiry_days)
    for unit_id in ids:
        S.examine_unit(USERS["dimas"], unit_id, abo_match=True, rh_match=True, checklist=ALL_OK, result="Layak")
    return ids


def request(group: str = "O+", qty: int = 1, actor: str = "arif", priority: str = "Biasa", mrn: str | None = None) -> str:
    return S.create_request(USERS[actor], patient_name=f"Pasien {mrn or next(_bag)}", mrn=mrn or f"RM{next(_bag)}",
                            service_unit="", doctor="", diagnosis="Uji", abo=group[:-1], rhesus=group[-1],
                            component="PRC", quantity=qty, priority=priority, needed_date=S.today(),
                            indication="Anemia simtomatik", consent=True)


def ready_request(group: str = "O+", qty: int = 1) -> str:
    request_id = request(group, qty)
    S.decide_request(USERS["dimas"], request_id, approve=True, form_complete=True)
    sample = S.collect_sample(USERS["maya"], request_id, identity_verified=True, label_ok=True)
    assert S.receive_sample(USERS["sari"], sample, criteria={c: True for c in S.SAMPLE_CRITERIA},
                            tested_abo=group[:-1], tested_rh=group[-1]) == "Diterima"
    return request_id


def unit(unit_id: str) -> dict:
    return S.find_unit(unit_id)


def issue(unit_id: str) -> str:
    return S.issue_unit(USERS["dimas"], unit_id, scanned_id=unit_id, checklist={c: True for c in S.ISSUE_CHECKLIST},
                        receiver_name="Ns. Maya")


class Workflow(unittest.TestCase):
    def test_tc01_login_and_lockout(self):
        self.assertEqual(S.authenticate("dimas", S.DEMO_PASSWORD)["role"], S.ROLE_PETUGAS)
        with self.assertRaises(S.WorkflowError):
            S.authenticate("dimas", "salah")
        S.create_user(USERS["admin"], username="kunci", full_name="Uji Kunci", role=S.ROLE_PETUGAS, service_unit=None,
                      temporary_password="Sementara1")
        for _ in range(S.MAX_FAILED_LOGINS):
            with self.assertRaises(S.WorkflowError):
                S.authenticate("kunci", "salah123")
        with self.assertRaisesRegex(S.WorkflowError, "terkunci"):
            S.authenticate("kunci", "Sementara1")
        with self.assertRaisesRegex(S.WorkflowError, "Akses ditolak"):
            S.create_user(USERS["dimas"], username="x123", full_name="X", role=S.ROLE_PETUGAS, service_unit=None,
                          temporary_password="Sementara1")

    def test_tc02_batch_receive_quarantine_and_qr(self):
        ids = receive(5)
        self.assertEqual(len(set(ids)), 5)
        self.assertTrue(all(unit(i)["status"] == S.KARANTINA and unit(i)["location"] == S.QUARANTINE_LOCATION for i in ids))
        self.assertTrue(S.qr_svg_data_uri(ids[0]).startswith("data:image/svg+xml"))
        with self.assertRaisesRegex(S.WorkflowError, "ganda"):
            S.receive_units(USERS["dimas"], supplier=S.SUPPLIERS[0], bag_numbers=["DUP1", "DUP1"], abo="A", rhesus="+",
                            component="PRC", volume_ml=250, collection_date=S.today(), received_date=S.today(),
                            expiry_date=S.today() + timedelta(days=5), visual_ok=True)
        with self.assertRaisesRegex(S.WorkflowError, "kedaluwarsa"):
            receive(1, expiry_days=-1)

    def test_tc03_quarantine_cannot_be_used(self):
        quarantined = receive(1, "B-")[0]
        request_id = ready_request("B-")
        self.assertNotIn(quarantined, [row["unit_id"] for row in S.candidate_units(request_id)])
        with self.assertRaises(S.WorkflowError):
            S.record_crossmatch(USERS["dimas"], request_id, quarantined, result="Kompatibel")
        with self.assertRaises(S.WorkflowError):
            issue(quarantined)

    def test_tc04_examination_rules(self):
        unit_id = receive(1)[0]
        with self.assertRaisesRegex(S.WorkflowError, "semua kriteria"):
            S.examine_unit(USERS["dimas"], unit_id, abo_match=True, rh_match=True,
                           checklist={**ALL_OK, S.EXAM_CHECKLIST[0]: False}, result="Layak")
        S.examine_unit(USERS["dimas"], unit_id, abo_match=True, rh_match=True, checklist=ALL_OK, result="Layak")
        self.assertEqual(unit(unit_id)["status"], S.TERSEDIA)
        bad = receive(1)[0]
        S.examine_unit(USERS["dimas"], bad, abo_match=True, rh_match=True, checklist=ALL_OK, result="Tidak layak",
                       notes="Hemolisis")
        self.assertEqual(unit(bad)["status"], S.TIDAK_LAYAK)

    def test_tc05_request_rules_and_scope(self):
        with self.assertRaisesRegex(S.WorkflowError, "consent"):
            S.create_request(USERS["arif"], patient_name="A", mrn="RMX1", service_unit="", doctor="", diagnosis="d",
                             abo="O", rhesus="+", component="PRC", quantity=1, priority="Biasa", needed_date=S.today(),
                             indication="i", consent=False)
        request_id = request(actor="arif")
        with self.assertRaisesRegex(S.WorkflowError, "unit layanan lain"):
            S.collect_sample(USERS["bayu"], request_id, identity_verified=True, label_ok=True)
        with self.assertRaisesRegex(S.WorkflowError, "Akses ditolak"):
            S.decide_request(USERS["arif"], request_id, approve=True, form_complete=True)

    def test_tc06_sample_rejection_and_discrepancy(self):
        request_id = request("A+")
        S.decide_request(USERS["hendra"], request_id, approve=True, form_complete=True)
        sample = S.collect_sample(USERS["maya"], request_id, identity_verified=True, label_ok=True)
        result = S.receive_sample(USERS["sari"], sample, criteria={**{c: True for c in S.SAMPLE_CRITERIA},
                                                                   "Tidak hemolisis": False}, tested_abo="A", tested_rh="+")
        self.assertEqual(result, "Ditolak")
        sample = S.collect_sample(USERS["maya"], request_id, identity_verified=True, label_ok=True)
        result = S.receive_sample(USERS["sari"], sample, criteria={c: True for c in S.SAMPLE_CRITERIA},
                                  tested_abo="B", tested_rh="+")
        self.assertEqual(result, "Discrepancy")
        self.assertEqual(S._get_request_public(request_id)["sample_status"], S.SAMPLE_DISCREPANCY)

    def test_tc07_crossmatch_fefo(self):
        late = stock(1, "AB+", expiry_days=30)[0]
        early = stock(1, "AB+", expiry_days=4)[0]
        request_id = ready_request("AB+")
        self.assertEqual(S.candidate_units(request_id)[0]["unit_id"], early)
        S.record_crossmatch(USERS["dimas"], request_id, early, result="Inkompatibel")
        self.assertEqual(unit(early)["status"], S.TERSEDIA)
        S.record_crossmatch(USERS["dimas"], request_id, late, result="Kompatibel")
        self.assertEqual(unit(late)["status"], S.SIAP)
        self.assertEqual(S._get_request_public(request_id)["status"], S.REQ_SIAP)

    def test_tc08_issue_requires_scan_and_checklist(self):
        unit_id = stock(1, "A-")[0]
        request_id = ready_request("A-")
        S.record_crossmatch(USERS["dimas"], request_id, unit_id, result="Kompatibel")
        with self.assertRaisesRegex(S.WorkflowError, "ID tidak cocok"):
            S.issue_unit(USERS["dimas"], unit_id, scanned_id="BD-LAIN", checklist={c: True for c in S.ISSUE_CHECKLIST},
                         receiver_name="X")
        with self.assertRaisesRegex(S.WorkflowError, "dicentang"):
            S.issue_unit(USERS["dimas"], unit_id, scanned_id=unit_id, checklist={}, receiver_name="X")
        # Kantong menjadi kedaluwarsa setelah disiapkan: tetap diblokir.
        with sqlite3.connect(S.DB_PATH) as connection:
            connection.execute("UPDATE blood_units SET expiry_date = ? WHERE unit_id = ?",
                               (str(S.today() - timedelta(days=1)), unit_id))
        with self.assertRaisesRegex(S.WorkflowError, "kedaluwarsa"):
            issue(unit_id)

    def test_tc09_transfusion_two_person_check(self):
        unit_id = stock(1, "O-")[0]
        request_id = ready_request("O-")
        S.record_crossmatch(USERS["dimas"], request_id, unit_id, result="Kompatibel")
        issue(unit_id)
        with self.assertRaisesRegex(S.WorkflowError, "petugas kedua"):
            S.start_transfusion(USERS["maya"], unit_id, scanned_id=unit_id, identity_ok=True,
                                second_verifier=USERS["maya"]["full_name"], vitals_pre=VITALS)
        self.assertEqual(S.start_transfusion(USERS["maya"], unit_id, scanned_id=unit_id, identity_ok=False,
                                             second_verifier="Ns. Dewi", vitals_pre=VITALS), "mismatch")
        self.assertEqual(unit(unit_id)["status"], S.DIKELUARKAN)
        S.start_transfusion(USERS["maya"], unit_id, scanned_id=unit_id, identity_ok=True, second_verifier="Ns. Dewi",
                            vitals_pre=VITALS)
        S.finish_transfusion(USERS["maya"], unit_id, vitals_15=VITALS, vitals_post=VITALS)
        self.assertEqual(unit(unit_id)["status"], S.DITRANSFUSIKAN)
        self.assertEqual(S._get_request_public(request_id)["status"], S.REQ_SELESAI)

    def test_tc10_return_and_disposal_approval(self):
        unit_id = stock(1, "B+")[0]
        request_id = ready_request("B+")
        S.record_crossmatch(USERS["dimas"], request_id, unit_id, result="Kompatibel")
        issue(unit_id)
        S.return_unit(USERS["maya"], unit_id, reason="Batal", minutes_out=90, condition_ok=True)
        with self.assertRaisesRegex(S.WorkflowError, "batas"):
            S.recheck_unit(USERS["dimas"], unit_id, checklist={c: True for c in S.RECHECK_CHECKLIST}, location=S.LOCATIONS[1])
        disposal = S.propose_disposal(USERS["dimas"], unit_id, reason="Lewat batas waktu", report_number="BA/1",
                                      witness="Sari", method=S.DISPOSAL_METHODS[0])
        with self.assertRaisesRegex(S.WorkflowError, "Akses ditolak"):
            S.decide_disposal(USERS["dimas"], disposal, approve=True)
        S.decide_disposal(USERS["hendra"], disposal, approve=True)
        self.assertEqual(unit(unit_id)["status"], S.DIMUSNAHKAN)

    def test_tc11_scan_logged_and_events_append_only(self):
        unit_id = receive(1)[0]
        S.record_scan(USERS["dimas"], unit_id)
        self.assertIn("QR dipindai", [event["action"] for event in S.unit_events(unit_id)])
        with sqlite3.connect(S.DB_PATH) as connection:
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("DELETE FROM unit_events WHERE unit_id = ?", (unit_id,))
            with self.assertRaises(sqlite3.DatabaseError):
                connection.execute("UPDATE audit_log SET action = 'x'")

    def test_tc12_pmi_manifest_retur_recall(self):
        pmi = USERS["pmi"]
        sr = S.create_supply_request(USERS["dimas"], supplier=S.SUPPLIERS[0], abo="O", rhesus="+", component="PRC",
                                     quantity=2, priority="Biasa")
        S.respond_supply_request(pmi, sr, accept=True)
        items = [{"bag_number": bag, "donor_code": "DN-UJI-RC", "abo": "O", "rhesus": "+", "component": "PRC",
                  "volume_ml": 250, "collection_date": S.today() - timedelta(days=1),
                  "expiry_date": S.today() + timedelta(days=30)} for bag in bags(2)]
        manifest = S.create_manifest(pmi, items=items, courier="Kurir", document_number="SJ-1", supply_request_id=sr)
        item_ids = [row["id"] for row in S.fetch_all("SELECT id FROM manifest_items WHERE manifest_id = ?", (manifest,))]
        result = S.receive_manifest(USERS["dimas"], manifest, transport_temp=4.0, documents_ok=True,
                                    rejections={item_ids[1]: "Kantong bocor"})
        self.assertEqual(len(result["accepted"]), 1)
        self.assertEqual(unit(result["accepted"][0])["status"], S.KARANTINA)
        retur = S.fetch_one("SELECT * FROM returns_to_utd WHERE bag_number = ?", (result["rejected"][0],))
        self.assertIsNotNone(retur)
        S.decide_return(pmi, retur["id"], approve=True)
        recall = S.issue_recall(pmi, reason="Uji susulan reaktif", donor_code="DN-UJI-RC")
        self.assertEqual(unit(result["accepted"][0])["status"], S.DIBLOKIR)
        self.assertEqual(len(recall["affected"]), 1)
        other_pmi = {**pmi, "service_unit": S.SUPPLIERS[1]}
        with self.assertRaisesRegex(S.WorkflowError, "UTD lain"):
            S.decide_return(other_pmi, S.create_return(USERS["dimas"], result["accepted"][0], reason="Recall"), approve=True)


class SeedData(unittest.TestCase):
    def test_seed_is_consistent(self):
        path = Path(_TMP) / "seed.db"
        original = S.DB_PATH
        S.DB_PATH = path
        try:
            S.init_db(seed=True)
            self.assertGreater(S.dashboard_kpis()["stok_tersedia"], 20)
            bad = S.fetch_one("""SELECT COUNT(*) AS n FROM crossmatches x JOIN blood_units u USING(unit_id)
                                 WHERE x.started_at < u.received_at""")["n"]
            self.assertEqual(bad, 0)
        finally:
            S.DB_PATH = original


if __name__ == "__main__":
    unittest.main()
