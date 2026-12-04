"""SQLite persistence and workflow rules for the academic BDRS prototype."""

from __future__ import annotations

import json
import hashlib
import hmac
import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from collections.abc import Iterator, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any


APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SIMRS_DB_PATH", APP_DIR / "simrs_bdrs.db"))
PASSWORD_ITERATIONS = 310_000
DEMO_ACCOUNTS = (
    ("dokter.demo", "Dokter Demo", "Dokter", "DemoDokter!2026"),
    ("perawat.demo", "Perawat Demo", "Perawat", "DemoPerawat!2026"),
    ("bdrs.demo", "Petugas BDRS Demo", "Petugas BDRS", "DemoBDRS!2026"),
)


def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def _password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds)
        )
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False

ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "Diterima": {"Tersedia", "Ditolak", "Karantina"},
    "Tersedia": {"Direservasi", "Kedaluwarsa", "Karantina", "Ditarik"},
    "Direservasi": {"Crossmatch", "Tersedia", "Karantina"},
    "Crossmatch": {"Siap Diserahkan", "Karantina", "Ditolak"},
    "Siap Diserahkan": {"Diserahkan", "Tersedia", "Karantina"},
    "Diserahkan": {"Ditransfusikan", "Dikembalikan ke stok", "Karantina"},
    "Ditransfusikan": {"Selesai", "Karantina"},
    "Kedaluwarsa": {"Dimusnahkan"},
    "Karantina": {"Tersedia", "Ditolak", "Dikembalikan ke UTD", "Dimusnahkan"},
    "Ditarik": {"Karantina", "Dikembalikan ke UTD", "Dimusnahkan"},
    "Ditolak": {"Dikembalikan ke UTD", "Dimusnahkan"},
    "Dikembalikan ke stok": {"Tersedia", "Karantina"},
    "Selesai": set(),
    "Dimusnahkan": set(),
    "Dikembalikan ke UTD": set(),
}


class WorkflowError(ValueError):
    """A workflow action was invalid; rejected attempts are persisted to audit."""


@contextmanager
def connect_db() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}


def _add_column(connection: sqlite3.Connection, table: str, name: str, declaration: str) -> None:
    if name not in _columns(connection, table):
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")


def _audit(
    connection: sqlite3.Connection,
    entity_type: str,
    entity_id: str,
    actor: str,
    old_status: str | None,
    new_status: str | None,
    reason: str,
) -> None:
    connection.execute(
        """INSERT INTO audit_log(entity_type,entity_id,event_time,actor,old_status,new_status,details)
           VALUES(?,?,?,?,?,?,?)""",
        (entity_type, str(entity_id), now_iso(), actor, old_status, new_status, reason),
    )


def _history(
    connection: sqlite3.Connection,
    unit_number: str,
    actor: str,
    old_status: str | None,
    new_status: str,
    reason: str,
    order_code: str | None = None,
    patient_name: str | None = None,
    outcome: str = "OK",
) -> None:
    connection.execute(
        """INSERT INTO blood_unit_history
           (unit_number,event_time,actor,old_status,new_status,reason,order_code,patient_name,outcome)
           VALUES(?,?,?,?,?,?,?,?,?)""",
        (unit_number, now_iso(), actor, old_status, new_status, reason, order_code, patient_name, outcome),
    )


def init_db(seed: bool = True) -> None:
    """Create or safely extend the database, preserving any existing records."""
    with connect_db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_code TEXT NOT NULL UNIQUE,
                patient_name TEXT NOT NULL,
                medical_record_no TEXT,
                blood_group TEXT NOT NULL,
                component TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                urgency TEXT NOT NULL,
                indication TEXT NOT NULL,
                status TEXT NOT NULL,
                requested_by TEXT,
                created_at TEXT NOT NULL,
                consent INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sample_code TEXT NOT NULL UNIQUE,
                order_id INTEGER,
                patient_name TEXT NOT NULL,
                collected_at TEXT,
                received_at TEXT,
                status TEXT NOT NULL,
                rejection_reason TEXT,
                abo_result TEXT,
                rhesus_result TEXT,
                antibody_screen TEXT,
                crossmatch_result TEXT,
                processed_by TEXT,
                crossmatch_decision TEXT,
                FOREIGN KEY(order_id) REFERENCES orders(id)
            );
            CREATE TABLE IF NOT EXISTS blood_units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unit_number TEXT NOT NULL UNIQUE,
                blood_group TEXT NOT NULL,
                component TEXT NOT NULL,
                volume_ml INTEGER,
                expires_on TEXT NOT NULL,
                source TEXT NOT NULL,
                donor_code TEXT,
                status TEXT NOT NULL,
                location TEXT,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                event_time TEXT NOT NULL,
                actor TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT,
                details TEXT
            );
            CREATE TABLE IF NOT EXISTS transfusion_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER,
                unit_number TEXT,
                verified_by_1 TEXT,
                verified_by_2 TEXT,
                started_at TEXT,
                completed_at TEXT,
                vital_signs TEXT,
                reaction TEXT,
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(unit_number) REFERENCES blood_units(unit_number)
            );
            CREATE TABLE IF NOT EXISTS order_units (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                unit_number TEXT NOT NULL,
                linked_at TEXT NOT NULL,
                linked_by TEXT NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(id),
                FOREIGN KEY(unit_number) REFERENCES blood_units(unit_number)
            );
            CREATE TABLE IF NOT EXISTS blood_unit_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unit_number TEXT NOT NULL,
                event_time TEXT NOT NULL,
                actor TEXT NOT NULL,
                old_status TEXT,
                new_status TEXT NOT NULL,
                reason TEXT NOT NULL,
                order_code TEXT,
                patient_name TEXT,
                outcome TEXT NOT NULL DEFAULT 'OK',
                FOREIGN KEY(unit_number) REFERENCES blood_units(unit_number)
            );
            CREATE TABLE IF NOT EXISTS recall_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                donor_code TEXT NOT NULL,
                trigger TEXT NOT NULL,
                event_time TEXT NOT NULL,
                actor TEXT NOT NULL,
                affected_units TEXT NOT NULL,
                affected_orders TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('Dokter','Perawat','Petugas BDRS')),
                password_hash TEXT NOT NULL,
                must_change_password INTEGER NOT NULL DEFAULT 1,
                active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            );
            """
        )

        _add_column(connection, "orders", "consent", "INTEGER NOT NULL DEFAULT 1")
        _add_column(connection, "samples", "crossmatch_decision", "TEXT")
        _add_column(connection, "transfusion_events", "vital_signs", "TEXT")
        _add_column(connection, "transfusion_events", "reaction", "TEXT")
        _add_column(connection, "blood_units", "donor_code", "TEXT")

        # A safely returned unit may be reserved by a later order while its old trace remains.
        unique_unit_index = False
        for index in connection.execute("PRAGMA index_list(order_units)").fetchall():
            if index["unique"]:
                index_name = index["name"].replace('"', '""')
                indexed_columns = [
                    item["name"] for item in connection.execute(f'PRAGMA index_info("{index_name}")')
                ]
                if indexed_columns == ["unit_number"]:
                    unique_unit_index = True
                    break
        if unique_unit_index:
            connection.execute("ALTER TABLE order_units RENAME TO order_units_legacy")
            connection.execute(
                """CREATE TABLE order_units (
                     id INTEGER PRIMARY KEY AUTOINCREMENT,order_id INTEGER NOT NULL,
                     unit_number TEXT NOT NULL,linked_at TEXT NOT NULL,linked_by TEXT NOT NULL,
                     FOREIGN KEY(order_id) REFERENCES orders(id),
                     FOREIGN KEY(unit_number) REFERENCES blood_units(unit_number))"""
            )
            connection.execute(
                """INSERT INTO order_units(id,order_id,unit_number,linked_at,linked_by)
                   SELECT id,order_id,unit_number,linked_at,linked_by FROM order_units_legacy"""
            )
            connection.execute("DROP TABLE order_units_legacy")

        # Keep old databases usable and backfill tracking history for units created in phase 1.
        existing_units = connection.execute(
            """SELECT bu.unit_number,bu.status FROM blood_units bu
               WHERE NOT EXISTS (SELECT 1 FROM blood_unit_history h WHERE h.unit_number=bu.unit_number)"""
        ).fetchall()
        for unit in existing_units:
            _history(connection, unit["unit_number"], "Sistem", None, unit["status"], "Riwayat awal/migrasi")

        if not seed:
            return

        if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            for username, display_name, role, password in DEMO_ACCOUNTS:
                connection.execute(
                    """INSERT INTO users(username,display_name,role,password_hash,must_change_password,created_at)
                       VALUES(?,?,?,?,1,?)""",
                    (username, display_name, role, _hash_password(password), now_iso()),
                )

        # Seed only a truly empty clinical database. Seeding each table separately
        # can mix demo patients or units into a database that already has real data.
        has_existing_workflow_data = any(
            connection.execute(f"SELECT EXISTS(SELECT 1 FROM {table} LIMIT 1)").fetchone()[0]
            for table in ("orders", "samples", "blood_units")
        )
        should_seed_demo = not has_existing_workflow_data

        if should_seed_demo and connection.execute("SELECT COUNT(*) FROM blood_units").fetchone()[0] == 0:
            unit_seed = [
                ("BD-26001", "O+", "PRC", 250, 2), ("BD-26002", "O+", "PRC", 250, 18),
                ("BD-26003", "O+", "TC", 300, 4), ("BD-26004", "A+", "PRC", 250, 26),
                ("BD-26005", "A+", "FFP", 200, 5), ("BD-26006", "A-", "PRC", 250, 40),
                ("BD-26007", "B+", "PRC", 250, 11), ("BD-26008", "B+", "TC", 300, 3),
                ("BD-26009", "B-", "PRC", 250, 33), ("BD-26010", "AB+", "FFP", 200, 19),
                ("BD-26011", "AB-", "PRC", 250, 45), ("BD-26012", "O-", "PRC", 250, 7),
            ]
            today = date.today()
            for seed_index, (number, group, component, volume, days) in enumerate(unit_seed, start=1):
                donor_code = f"DNR-DEMO-{(seed_index + 1) // 2:02d}"
                connection.execute(
                    """INSERT INTO blood_units
                       (unit_number,blood_group,component,volume_ml,expires_on,source,donor_code,status,location,created_at)
                       VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (number, group, component, volume, (today + timedelta(days=days)).isoformat(),
                     "UTD PMI Demo", donor_code, "Diterima", "Lemari BDRS A", now_iso()),
                )
                _history(connection, number, "Sistem", None, "Diterima", "Seed awal")
                connection.execute(
                    "UPDATE blood_units SET status='Tersedia' WHERE unit_number=?", (number,)
                )
                _history(connection, number, "Sistem", "Diterima", "Tersedia", "Lulus pemeriksaan penerimaan seed")

        if should_seed_demo and connection.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 0:
            sample_orders = [
                ("ORD-DEMO-001", "Pasien Demo 01", "RM-DEMO-001", "O+", "PRC", 1, "Biasa",
                 "Anemia simptomatik", "Menunggu sampel", "dr. Demo"),
                ("ORD-DEMO-002", "Pasien Demo 02", "RM-DEMO-002", "A+", "TC", 1, "Cito",
                 "Trombositopenia", "Menunggu sampel", "dr. Demo"),
            ]
            for row in sample_orders:
                connection.execute(
                    """INSERT INTO orders
                       (order_code,patient_name,medical_record_no,blood_group,component,quantity,urgency,
                        indication,status,requested_by,created_at,consent)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (*row, now_iso()),
                )
                order_id = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
                sample_code = f"SMP-{uuid.uuid4().hex[:8].upper()}"
                connection.execute(
                    """INSERT INTO samples(sample_code,order_id,patient_name,status)
                       VALUES(?,?,?,'Menunggu sampel')""",
                    (sample_code, order_id, row[1]),
                )
                _audit(connection, "order", row[0], "Sistem", None, row[8], "Seed awal")
                _audit(connection, "sample", sample_code, "Sistem", None, "Menunggu sampel", "Seed awal")

        expired_units = connection.execute(
            "SELECT unit_number FROM blood_units WHERE status='Tersedia' AND expires_on < ?",
            (date.today().isoformat(),),
        ).fetchall()
        for expired in expired_units:
            number = expired["unit_number"]
            connection.execute("UPDATE blood_units SET status='Kedaluwarsa' WHERE unit_number=?", (number,))
            _audit(connection, "blood_unit", number, "Sistem", "Tersedia", "Kedaluwarsa",
                   "Kedaluwarsa otomatis saat aplikasi dibuka")
            _history(connection, number, "Sistem", "Tersedia", "Kedaluwarsa",
                     "Kedaluwarsa otomatis saat aplikasi dibuka")


def _log_order_status(
    connection: sqlite3.Connection, order_id: int, actor: str, new_status: str, reason: str
) -> None:
    row = connection.execute("SELECT order_code,status FROM orders WHERE id=?", (order_id,)).fetchone()
    if row is None:
        raise WorkflowError("Order tidak ditemukan.")
    if row["status"] == new_status:
        return
    connection.execute("UPDATE orders SET status=? WHERE id=?", (new_status, order_id))
    _audit(connection, "order", row["order_code"], actor, row["status"], new_status, reason)


def create_order(
    *, patient_name: str, medical_record_no: str, blood_group: str, component: str,
    quantity: int, urgency: str, indication: str, consent: bool, actor: str,
) -> str:
    if not consent:
        raise WorkflowError("Informed consent harus dikonfirmasi sebelum order disimpan.")
    if not patient_name.strip() or not indication.strip() or quantity < 1:
        raise WorkflowError("Nama pasien, indikasi, dan jumlah wajib diisi dengan benar.")
    order_code = f"ORD-{datetime.now():%y%m%d}-{uuid.uuid4().hex[:6].upper()}"
    sample_code = f"SMP-{uuid.uuid4().hex[:8].upper()}"
    with connect_db() as connection:
        cursor = connection.execute(
            """INSERT INTO orders
               (order_code,patient_name,medical_record_no,blood_group,component,quantity,urgency,
                indication,status,requested_by,created_at,consent)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,1)""",
            (order_code, patient_name.strip(), medical_record_no.strip(), blood_group,
             component, quantity, urgency, indication.strip(), "Menunggu sampel", actor, now_iso()),
        )
        order_id = cursor.lastrowid
        connection.execute(
            "INSERT INTO samples(sample_code,order_id,patient_name,status) VALUES(?,?,?,'Menunggu sampel')",
            (sample_code, order_id, patient_name.strip()),
        )
        _audit(connection, "order", order_code, actor, None, "Menunggu sampel", "Order baru; consent dikonfirmasi")
        _audit(connection, "sample", sample_code, actor, None, "Menunggu sampel", "Sampel dibuat dari order")
    return order_code


def decide_sample(sample_id: int, *, accept: bool, actor: str, reason: str = "") -> None:
    with connect_db() as connection:
        sample = connection.execute(
            """SELECT s.*,o.id AS parent_order_id,o.order_code FROM samples s
               LEFT JOIN orders o ON o.id=s.order_id WHERE s.id=?""", (sample_id,)
        ).fetchone()
        if sample is None:
            raise WorkflowError("Sampel tidak ditemukan.")
        if sample["status"] not in {"Menunggu sampel", "Diterima"}:
            raise WorkflowError(f"Sampel berstatus {sample['status']} dan tidak bisa diproses ulang.")
        if not accept and not reason.strip():
            raise WorkflowError("Alasan penolakan wajib diisi.")
        old = sample["status"]
        new = "Diterima" if accept else "Ditolak"
        connection.execute(
            """UPDATE samples SET status=?,received_at=?,rejection_reason=?,processed_by=? WHERE id=?""",
            (new, now_iso() if accept else sample["received_at"], None if accept else reason.strip(), actor, sample_id),
        )
        _audit(connection, "sample", sample["sample_code"], actor, old, new,
               "Sampel diterima" if accept else f"Sampel ditolak: {reason.strip()}")
        if sample["parent_order_id"]:
            _log_order_status(connection, sample["parent_order_id"], actor,
                              "Sampel diterima" if accept else "Sampel ditolak",
                              "Sampel diterima BDRS" if accept else f"Sampel ditolak: {reason.strip()}")


def create_replacement_sample(order_id: int, actor: str) -> str:
    with connect_db() as connection:
        order = connection.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise WorkflowError("Order tidak ditemukan.")
        if order["status"] in {"Selesai", "Dibatalkan", "Reaksi transfusi"}:
            raise WorkflowError(f"Order berstatus {order['status']} tidak dapat dibuatkan sampel ulang.")
        active = connection.execute(
            "SELECT 1 FROM samples WHERE order_id=? AND status IN ('Menunggu sampel','Diterima')",
            (order_id,),
        ).fetchone()
        if active:
            raise WorkflowError("Order masih memiliki sampel aktif yang belum ditutup.")
        sample_code = f"SMP-{uuid.uuid4().hex[:8].upper()}"
        connection.execute(
            "INSERT INTO samples(sample_code,order_id,patient_name,status) VALUES(?,?,?,'Menunggu sampel')",
            (sample_code, order_id, order["patient_name"]),
        )
        _audit(connection, "sample", sample_code, actor, None, "Menunggu sampel", "Pengambilan ulang setelah sampel sebelumnya ditolak")
        _log_order_status(connection, order_id, actor, "Menunggu sampel", f"Sampel ulang dibuat: {sample_code}")
    return sample_code


def save_crossmatch(
    sample_id: int, *, abo: str, rhesus: str, antibody_screen: str,
    decision: str, selected_units: Sequence[str], actor: str,
) -> None:
    if decision not in {"Cocok", "Tidak cocok"}:
        raise WorkflowError("Pilih keputusan crossmatch cocok atau tidak cocok.")
    with connect_db() as connection:
        sample = connection.execute(
            """SELECT s.*,o.id AS parent_order_id,o.order_code,o.patient_name AS order_patient,
                      o.blood_group AS order_group,o.component AS order_component,o.quantity,o.status AS order_status
               FROM samples s LEFT JOIN orders o ON o.id=s.order_id WHERE s.id=?""", (sample_id,)
        ).fetchone()
        if sample is None:
            raise WorkflowError("Sampel tidak ditemukan.")
        if sample["status"] != "Diterima":
            raise WorkflowError("Sampel harus berstatus Diterima sebelum hasil crossmatch dicatat.")
        if decision == "Cocok":
            if not sample["parent_order_id"]:
                raise WorkflowError("Sampel ini tidak terhubung ke order.")
            expected_abo = sample["order_group"][:-1]
            expected_rh = "Positif" if sample["order_group"].endswith("+") else "Negatif"
            if abo != expected_abo or rhesus != expected_rh:
                raise WorkflowError(
                    "Hasil ABO/Rh pasien tidak sama dengan data order. Tahan pelepasan dan selesaikan discrepancy dahulu."
                )
            if antibody_screen != "Negatif":
                raise WorkflowError(
                    "Skrining antibodi harus negatif untuk keputusan cocok rutin. Lanjutkan identifikasi antibodi/pemeriksaan lanjutan."
                )
            if len(set(selected_units)) < sample["quantity"]:
                raise WorkflowError(f"Pilih minimal {sample['quantity']} kantong untuk order ini.")
            placeholders = ",".join("?" for _ in selected_units)
            units = connection.execute(
                f"SELECT * FROM blood_units WHERE unit_number IN ({placeholders})", tuple(selected_units)
            ).fetchall()
            if len(units) != len(set(selected_units)):
                raise WorkflowError("Satu atau lebih nomor kantong tidak ditemukan.")
            today = date.today().isoformat()
            for unit in units:
                if unit["status"] != "Tersedia":
                    raise WorkflowError(f"Kantong {unit['unit_number']} tidak tersedia (status {unit['status']}).")
                if unit["expires_on"] < today:
                    raise WorkflowError(f"Kantong {unit['unit_number']} sudah kedaluwarsa.")
                if unit["blood_group"] != sample["order_group"] or unit["component"] != sample["order_component"]:
                    raise WorkflowError(
                        f"Kantong {unit['unit_number']} tidak sesuai golongan/komponen order. "
                        "Prototipe ini menggunakan pencocokan exact-match; validasi klinis tetap diperlukan."
                    )

        old = sample["status"]
        crossmatch_text = "Kompatibel" if decision == "Cocok" else "Inkompatibel"
        connection.execute(
            """UPDATE samples SET abo_result=?,rhesus_result=?,antibody_screen=?,crossmatch_result=?,
               crossmatch_decision=?,status=?,processed_by=? WHERE id=?""",
            (abo, rhesus, antibody_screen, crossmatch_text, decision,
             "Cocok" if decision == "Cocok" else "Pemeriksaan lanjutan", actor, sample_id),
        )
        new_sample_status = "Cocok" if decision == "Cocok" else "Pemeriksaan lanjutan"
        _audit(connection, "sample", sample["sample_code"], actor, old, new_sample_status,
               f"ABO {abo}; Rh {rhesus}; skrining antibodi {antibody_screen}; crossmatch {decision}")

        if decision == "Cocok":
            for unit in units:
                connection.execute(
                    "INSERT INTO order_units(order_id,unit_number,linked_at,linked_by) VALUES(?,?,?,?)",
                    (sample["parent_order_id"], unit["unit_number"], now_iso(), actor),
                )
                for target, reason in (
                    ("Direservasi", f"Reservasi untuk {sample['order_code']}"),
                    ("Crossmatch", f"Crossmatch {decision}"),
                    ("Siap Diserahkan", "Hasil kompatibel; unit disiapkan untuk serah terima"),
                ):
                    _transition_in_connection(
                        connection, unit["unit_number"], target, actor, reason,
                        sample["order_code"], sample["order_patient"],
                    )
            _log_order_status(connection, sample["parent_order_id"], actor,
                              "Siap transfusi", "Crossmatch kompatibel; unit direservasi")
        else:
            if sample["parent_order_id"]:
                _log_order_status(connection, sample["parent_order_id"], actor,
                                  "Pemeriksaan lanjutan", "Crossmatch tidak cocok; unit tidak dilepas")


def register_unit(
    *, unit_number: str, blood_group: str, component: str, volume_ml: int,
    expires_on: str, source: str, location: str, accepted: bool, actor: str,
    donor_code: str = "",
) -> None:
    if date.fromisoformat(expires_on) < date.today():
        raise WorkflowError("Kantong kedaluwarsa tidak dapat diregistrasi sebagai stok baru.")
    if not unit_number.strip() or not source.strip():
        raise WorkflowError("Nomor kantong dan asal UTD wajib diisi.")
    with connect_db() as connection:
        status = "Diterima"
        connection.execute(
            """INSERT INTO blood_units
               (unit_number,blood_group,component,volume_ml,expires_on,source,donor_code,status,location,created_at)
               VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (unit_number.strip(), blood_group, component, volume_ml, expires_on,
             source.strip(), donor_code.strip() or None, status, location.strip(), now_iso()),
        )
        _history(connection, unit_number.strip(), actor, None, status, "Registrasi kantong; inspeksi penerimaan")
        _audit(connection, "blood_unit", unit_number.strip(), actor, None, status,
               "Penerimaan lulus inspeksi" if accepted else "Penerimaan perlu evaluasi lanjutan")
    transition_unit(
        unit_number.strip(), "Tersedia" if accepted else "Karantina", actor,
        "Lulus pemeriksaan penerimaan" if accepted else "Ditahan untuk evaluasi penerimaan",
    )


def _transition_in_connection(
    connection: sqlite3.Connection, unit_number: str, new_status: str, actor: str, reason: str,
    order_code: str | None = None, patient_name: str | None = None,
) -> None:
    unit = connection.execute("SELECT * FROM blood_units WHERE unit_number=?", (unit_number,)).fetchone()
    if unit is None:
        raise WorkflowError(f"Kantong {unit_number} tidak ditemukan.")
    old = unit["status"]
    if new_status not in ALLOWED_TRANSITIONS.get(old, set()):
        error = f"Transisi terlarang: {old} → {new_status} untuk kantong {unit_number}."
        _audit(connection, "invalid_transition", unit_number, actor, old, new_status,
               f"DITOLAK: {error} Alasan permintaan: {reason}")
        _history(connection, unit_number, actor, old, new_status, reason,
                 order_code, patient_name, outcome="DITOLAK")
        raise WorkflowError(error)
    connection.execute("UPDATE blood_units SET status=? WHERE unit_number=?", (new_status, unit_number))
    _audit(connection, "blood_unit", unit_number, actor, old, new_status, reason)
    _history(connection, unit_number, actor, old, new_status, reason, order_code, patient_name)


def transition_unit(
    unit_number: str, new_status: str, actor: str, reason: str,
    order_code: str | None = None, patient_name: str | None = None,
) -> None:
    """Apply an allowed status transition; every denial is also recorded in both logs."""
    if not reason.strip():
        reason = "Perubahan status"
    error: str | None = None
    with connect_db() as connection:
        try:
            _transition_in_connection(connection, unit_number, new_status, actor, reason, order_code, patient_name)
        except WorkflowError as exc:
            # Commit the denial audit entry, then report the rejected action to the caller.
            error = str(exc)
    if error:
        raise WorkflowError(error)


def _unit_order_context(connection: sqlite3.Connection, unit_number: str) -> sqlite3.Row:
    row = connection.execute(
        """SELECT ou.order_id,o.order_code,o.patient_name,o.status AS order_status
           FROM order_units ou JOIN orders o ON o.id=ou.order_id WHERE ou.unit_number=?
           ORDER BY ou.id DESC LIMIT 1""",
        (unit_number,),
    ).fetchone()
    if row is None:
        raise WorkflowError("Kantong belum ditautkan ke order melalui crossmatch.")
    return row


def handover_unit(
    unit_number: str, actor: str, second_verifier: str, vital_before: dict[str, Any]
) -> None:
    actor = actor.strip()
    second_verifier = second_verifier.strip()
    if not actor or not second_verifier:
        raise WorkflowError("Nama kedua petugas verifikasi wajib diisi.")
    if actor.casefold() == second_verifier.casefold():
        raise WorkflowError("Verifikasi serah terima harus dilakukan oleh dua petugas berbeda.")
    with connect_db() as connection:
        ctx = _unit_order_context(connection, unit_number)
        unit = connection.execute("SELECT status FROM blood_units WHERE unit_number=?", (unit_number,)).fetchone()
        if unit["status"] != "Siap Diserahkan":
            raise WorkflowError(f"Kantong belum siap diserahkan (status {unit['status']}).")
        if connection.execute(
            "SELECT 1 FROM transfusion_events WHERE unit_number=? AND completed_at IS NULL", (unit_number,)
        ).fetchone():
            raise WorkflowError("Kantong sudah memiliki proses serah/transfusi yang aktif.")
        connection.execute(
            """INSERT INTO transfusion_events
               (order_id,unit_number,verified_by_1,verified_by_2,vital_signs)
               VALUES(?,?,?,?,?)""",
            (ctx["order_id"], unit_number, actor, second_verifier,
             json.dumps({"sebelum": vital_before}, ensure_ascii=False)),
        )
        _audit(connection, "transfusion", unit_number, actor, None, "Verifikasi dua petugas",
               f"Pasien {ctx['patient_name']}; petugas kedua: {second_verifier}; vital sebelum transfusi")
        _transition_in_connection(
            connection, unit_number, "Diserahkan", actor,
            f"Serah terima dua petugas: {actor} dan {second_verifier}",
            ctx["order_code"], ctx["patient_name"],
        )


def begin_transfusion(unit_number: str, actor: str, vital_15_min: dict[str, Any]) -> None:
    with connect_db() as connection:
        ctx = _unit_order_context(connection, unit_number)
        event = connection.execute(
            "SELECT * FROM transfusion_events WHERE unit_number=? AND completed_at IS NULL ORDER BY id DESC LIMIT 1",
            (unit_number,),
        ).fetchone()
        if event is None:
            raise WorkflowError("Serah terima belum dicatat.")
        if event["started_at"]:
            raise WorkflowError("Transfusi sudah dimulai; gunakan pencatatan pascatransfusi.")
        values = json.loads(event["vital_signs"] or "{}")
        values["15_menit"] = vital_15_min
        connection.execute(
            "UPDATE transfusion_events SET started_at=?,vital_signs=? WHERE id=?",
            (now_iso(), json.dumps(values, ensure_ascii=False), event["id"]),
        )
        _log_order_status(connection, ctx["order_id"], actor, "Transfusi berjalan", "Transfusi dimulai")
        _transition_in_connection(
            connection, unit_number, "Ditransfusikan", actor,
            "Transfusi dimulai; monitoring 15 menit pertama", ctx["order_code"], ctx["patient_name"],
        )


def complete_transfusion(
    unit_number: str, actor: str, vital_after: dict[str, Any],
    outcome: str, note: str = "",
) -> None:
    if outcome not in {"Selesai", "Sisa dikembalikan", "Sisa dimusnahkan"}:
        raise WorkflowError("Pilih hasil akhir transfusi yang tersedia.")
    if outcome in {"Sisa dikembalikan", "Sisa dimusnahkan"} and not note.strip():
        raise WorkflowError("Alasan dan hasil evaluasi sisa kantong wajib diisi.")
    with connect_db() as connection:
        ctx = _unit_order_context(connection, unit_number)
        event = connection.execute(
            "SELECT * FROM transfusion_events WHERE unit_number=? AND completed_at IS NULL ORDER BY id DESC LIMIT 1",
            (unit_number,),
        ).fetchone()
        if event is None or not event["started_at"]:
            raise WorkflowError("Transfusi belum dimulai atau sudah ditutup.")
        values = json.loads(event["vital_signs"] or "{}")
        values["sesudah"] = vital_after
        connection.execute(
            "UPDATE transfusion_events SET completed_at=?,vital_signs=?,reaction=? WHERE id=?",
            (now_iso(), json.dumps(values, ensure_ascii=False), note.strip() or None, event["id"]),
        )
        _audit(connection, "transfusion", unit_number, actor, "Ditransfusikan", outcome,
               f"Monitoring sesudah; {note.strip()}".strip())

    if outcome == "Selesai":
        transition_unit(unit_number, "Selesai", actor, "Transfusi selesai; tanda vital sesudah dicatat",
                        ctx["order_code"], ctx["patient_name"])
    elif outcome == "Sisa dikembalikan":
        transition_unit(unit_number, "Karantina", actor,
                        "Sisa kantong dikembalikan; perlu evaluasi batas waktu dan kondisi",
                        ctx["order_code"], ctx["patient_name"])
        transition_unit(unit_number, "Tersedia", actor,
                        f"Sisa kantong dinyatakan layak oleh petugas: {note.strip()}",
                        ctx["order_code"], ctx["patient_name"])
    else:
        transition_unit(unit_number, "Karantina", actor,
                        "Sisa kantong tidak layak; dikarantina untuk pemusnahan",
                        ctx["order_code"], ctx["patient_name"])
        transition_unit(unit_number, "Dimusnahkan", actor,
                        f"Pemusnahan sisa kantong; {note.strip() or 'alasan dicatat'}",
                        ctx["order_code"], ctx["patient_name"])
    _close_order_if_complete(ctx["order_id"], actor)


def report_reaction(unit_number: str, actor: str, description: str) -> None:
    if not description.strip():
        raise WorkflowError("Uraian dugaan reaksi transfusi wajib diisi.")
    with connect_db() as connection:
        ctx = _unit_order_context(connection, unit_number)
        unit = connection.execute("SELECT status FROM blood_units WHERE unit_number=?", (unit_number,)).fetchone()
        if unit["status"] not in {"Diserahkan", "Ditransfusikan"}:
            raise WorkflowError("Laporan reaksi hanya dapat dibuat untuk kantong yang sudah diserahkan.")
        event = connection.execute(
            "SELECT * FROM transfusion_events WHERE unit_number=? AND completed_at IS NULL ORDER BY id DESC LIMIT 1",
            (unit_number,),
        ).fetchone()
        if event is None:
            raise WorkflowError("Riwayat serah terima tidak ditemukan.")
        connection.execute(
            "UPDATE transfusion_events SET completed_at=?,reaction=? WHERE id=?",
            (now_iso(), description.strip(), event["id"]),
        )
        _log_order_status(connection, ctx["order_id"], actor, "Reaksi transfusi", "Dugaan reaksi dilaporkan")
        _audit(connection, "hemovigilance", unit_number, actor, unit["status"], "Investigasi reaksi",
               description.strip())
    transition_unit(unit_number, "Karantina", actor,
                    f"Dugaan reaksi transfusi; hentikan penggunaan: {description.strip()}",
                    ctx["order_code"], ctx["patient_name"])


def return_undelivered(unit_number: str, actor: str, *, safe_to_return: bool, reason: str) -> None:
    if not reason.strip():
        raise WorkflowError("Hasil evaluasi pengembalian wajib diisi.")
    with connect_db() as connection:
        ctx = _unit_order_context(connection, unit_number)
        event = connection.execute(
            "SELECT * FROM transfusion_events WHERE unit_number=? AND completed_at IS NULL ORDER BY id DESC LIMIT 1",
            (unit_number,),
        ).fetchone()
        if event is None or event["started_at"]:
            raise WorkflowError("Pengembalian tanpa transfusi hanya berlaku sebelum transfusi dimulai.")
        connection.execute("UPDATE transfusion_events SET completed_at=?,reaction=? WHERE id=?",
                           (now_iso(), f"Dikembalikan: {reason.strip()}", event["id"]))
    if safe_to_return:
        transition_unit(unit_number, "Dikembalikan ke stok", actor,
                        f"Dikembalikan sebelum transfusi; evaluasi layak: {reason.strip()}",
                        ctx["order_code"], ctx["patient_name"])
        transition_unit(unit_number, "Tersedia", actor, "Evaluasi pengembalian lulus",
                        ctx["order_code"], ctx["patient_name"])
    else:
        transition_unit(unit_number, "Karantina", actor,
                        f"Pengembalian tidak memenuhi syarat: {reason.strip()}",
                        ctx["order_code"], ctx["patient_name"])
        transition_unit(unit_number, "Dimusnahkan", actor,
                        "Kantong tidak kembali ke kontrol penyimpanan; dimusnahkan",
                        ctx["order_code"], ctx["patient_name"])
    _close_order_if_complete(ctx["order_id"], actor)


def _close_order_if_complete(order_id: int, actor: str) -> None:
    terminal = {"Selesai", "Tersedia", "Dimusnahkan", "Dikembalikan ke UTD"}
    with connect_db() as connection:
        rows = connection.execute(
            """SELECT bu.status FROM order_units ou JOIN blood_units bu ON bu.unit_number=ou.unit_number
               WHERE ou.order_id=?""", (order_id,)
        ).fetchall()
        if rows and all(row["status"] in terminal for row in rows):
            _log_order_status(connection, order_id, actor, "Selesai", "Semua unit order sudah ditutup")


def register_vitals(
    unit_number: str, actor: str, phase: str, vital_signs: dict[str, Any]
) -> None:
    with connect_db() as connection:
        event = connection.execute(
            "SELECT * FROM transfusion_events WHERE unit_number=? ORDER BY id DESC LIMIT 1", (unit_number,)
        ).fetchone()
        if event is None:
            raise WorkflowError("Catat serah terima dahulu sebelum memasukkan tanda vital.")
        values = json.loads(event["vital_signs"] or "{}")
        values[phase] = vital_signs
        connection.execute("UPDATE transfusion_events SET vital_signs=? WHERE id=?",
                           (json.dumps(values, ensure_ascii=False), event["id"]))
        _audit(connection, "transfusion", unit_number, actor, None, f"Monitoring {phase}",
               json.dumps(vital_signs, ensure_ascii=False))


def cancel_order(order_id: int, actor: str, reason: str) -> None:
    if not reason.strip():
        raise WorkflowError("Alasan pembatalan wajib diisi.")
    with connect_db() as connection:
        order = connection.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise WorkflowError("Order tidak ditemukan.")
        if order["status"] in {"Selesai", "Reaksi transfusi"}:
            raise WorkflowError(f"Order berstatus {order['status']} tidak dapat dibatalkan.")
        linked = connection.execute(
            """SELECT bu.unit_number,bu.status FROM order_units ou JOIN blood_units bu ON bu.unit_number=ou.unit_number
               WHERE ou.order_id=?""", (order_id,)
        ).fetchall()
    for unit in linked:
        if unit["status"] in {"Direservasi", "Siap Diserahkan"}:
            transition_unit(unit["unit_number"], "Tersedia", actor,
                            f"Reservasi dilepas karena order dibatalkan: {reason.strip()}",
                            order["order_code"], order["patient_name"])
        elif unit["status"] == "Crossmatch":
            transition_unit(unit["unit_number"], "Karantina", actor,
                            f"Crossmatch dihentikan karena order dibatalkan: {reason.strip()}",
                            order["order_code"], order["patient_name"])
            transition_unit(unit["unit_number"], "Tersedia", actor,
                            "Evaluasi pengembalian unit setelah pembatalan lulus",
                            order["order_code"], order["patient_name"])
        elif unit["status"] == "Diserahkan":
            return_undelivered(unit["unit_number"], actor, safe_to_return=True, reason=reason)
        elif unit["status"] == "Ditransfusikan":
            raise WorkflowError("Order tidak dapat dibatalkan ketika transfusi sudah berlangsung.")
    with connect_db() as connection:
        _log_order_status(connection, order_id, actor, "Dibatalkan", reason.strip())
        samples = connection.execute("SELECT * FROM samples WHERE order_id=?", (order_id,)).fetchall()
        for sample in samples:
            if sample["status"] != "Dibatalkan":
                connection.execute("UPDATE samples SET status='Dibatalkan' WHERE id=?", (sample["id"],))
                _audit(connection, "sample", sample["sample_code"], actor, sample["status"],
                       "Dibatalkan", f"Order dibatalkan: {reason.strip()}")


def fetch_all(sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    with connect_db() as connection:
        return [dict(row) for row in connection.execute(sql, tuple(params)).fetchall()]


def fetch_one(sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    with connect_db() as connection:
        row = connection.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None


def authenticate_user(username: str, password: str) -> dict[str, Any] | None:
    username = username.strip()
    with connect_db() as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username=? COLLATE NOCASE AND active=1", (username,)
        ).fetchone()
        if user is None or not _password_matches(password, user["password_hash"]):
            _audit(connection, "auth", username or "(kosong)", "Sistem", None, "Gagal",
                   "Login gagal; username atau password tidak cocok")
            return None
        login_time = now_iso()
        connection.execute("UPDATE users SET last_login_at=? WHERE id=?", (login_time, user["id"]))
        _audit(connection, "auth", username, username, None, "Berhasil", "Login berhasil")
        return {
            "id": user["id"], "username": user["username"], "display_name": user["display_name"],
            "role": user["role"], "must_change_password": bool(user["must_change_password"]),
        }


def change_user_password(username: str, current_password: str, new_password: str) -> None:
    if len(new_password) < 12:
        raise WorkflowError("Password baru minimal 12 karakter.")
    with connect_db() as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username=? COLLATE NOCASE AND active=1", (username.strip(),)
        ).fetchone()
        if user is None or not _password_matches(current_password, user["password_hash"]):
            _audit(connection, "auth", username.strip(), "Sistem", None, "Gagal",
                   "Ganti password ditolak; kredensial tidak cocok")
            raise WorkflowError("Password saat ini salah.")
        if _password_matches(new_password, user["password_hash"]):
            raise WorkflowError("Password baru harus berbeda dari password saat ini.")
        connection.execute(
            "UPDATE users SET password_hash=?,must_change_password=0 WHERE id=?",
            (_hash_password(new_password), user["id"]),
        )
        _audit(connection, "auth", user["username"], user["username"], None, "Password diperbarui",
               "Password diganti; isi password tidak dicatat")


def dashboard_summary() -> tuple[int, int, int, list[dict[str, Any]]]:
    today = date.today().isoformat()
    soon = (date.today() + timedelta(days=7)).isoformat()
    with connect_db() as connection:
        active = connection.execute(
            "SELECT COUNT(*) FROM orders WHERE status NOT IN ('Selesai','Dibatalkan')"
        ).fetchone()[0]
        stock = connection.execute(
            "SELECT COUNT(*) FROM blood_units WHERE status='Tersedia' AND expires_on>=?", (today,)
        ).fetchone()[0]
        near = connection.execute(
            """SELECT COUNT(*) FROM blood_units WHERE status='Tersedia' AND expires_on BETWEEN ? AND ?""",
            (today, soon),
        ).fetchone()[0]
        by_group = [dict(row) for row in connection.execute(
            """SELECT blood_group AS golongan,COUNT(*) AS jumlah FROM blood_units
               WHERE status='Tersedia' AND expires_on>=? GROUP BY blood_group ORDER BY blood_group""", (today,)
        ).fetchall()]
    return active, stock, near, by_group


def stock_minimum_warnings(minimum: int = 2) -> list[dict[str, Any]]:
    today = date.today().isoformat()
    rows = fetch_all(
        """SELECT blood_group,COUNT(*) AS jumlah FROM blood_units
           WHERE status='Tersedia' AND expires_on>=? GROUP BY blood_group""", (today,)
    )
    counts = {row["blood_group"]: row["jumlah"] for row in rows}
    return [
        {"blood_group": group, "jumlah": counts.get(group, 0)}
        for group in ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
        if counts.get(group, 0) < minimum
    ]


def history_for_unit(unit_number: str) -> list[dict[str, Any]]:
    return fetch_all(
        """SELECT event_time,actor,old_status,new_status,reason,order_code,patient_name,outcome
           FROM blood_unit_history WHERE unit_number=? ORDER BY id""", (unit_number,)
    )


def recall_donor_units(donor_code: str, reason: str, actor: str) -> dict[str, Any]:
    """Record a donor recall and block every linked unit according to Diagram 3."""
    donor_code = donor_code.strip()
    reason = reason.strip()
    if not donor_code or not reason:
        raise WorkflowError("ID donor tersandi dan alasan recall wajib diisi.")
    with connect_db() as connection:
        units = connection.execute(
            "SELECT * FROM blood_units WHERE donor_code=? COLLATE NOCASE ORDER BY unit_number",
            (donor_code,),
        ).fetchall()
        if not units:
            raise WorkflowError("Tidak ada unit yang ditemukan untuk ID donor tersebut.")
        related_orders = connection.execute(
            """SELECT DISTINCT o.order_code,o.patient_name,o.status FROM order_units ou
               JOIN blood_units bu ON bu.unit_number=ou.unit_number
               JOIN orders o ON o.id=ou.order_id
               WHERE bu.donor_code=? COLLATE NOCASE ORDER BY o.order_code""",
            (donor_code,),
        ).fetchall()
        unit_contexts = {
            row["unit_number"]: connection.execute(
                """SELECT o.order_code,o.patient_name FROM order_units ou
                   JOIN orders o ON o.id=ou.order_id WHERE ou.unit_number=?
                   ORDER BY ou.id DESC LIMIT 1""", (row["unit_number"],),
            ).fetchone()
            for row in units
        }
        unit_ids = [row["unit_number"] for row in units]
        order_ids = [
            {"order_code": row["order_code"], "patient_name": row["patient_name"], "status": row["status"]}
            for row in related_orders
        ]
        cursor = connection.execute(
            """INSERT INTO recall_events(donor_code,trigger,event_time,actor,affected_units,affected_orders)
               VALUES(?,?,?,?,?,?)""",
            (donor_code, reason, now_iso(), actor, json.dumps(unit_ids, ensure_ascii=False),
             json.dumps(order_ids, ensure_ascii=False)),
        )
        recall_id = cursor.lastrowid
        _audit(connection, "recall", str(recall_id), actor, None, "Recall dimulai",
               f"Donor {donor_code}; {reason}; {len(unit_ids)} unit; {len(order_ids)} order/pasien tertaut")
        for unit in units:
            status = unit["status"]
            if status == "Tersedia":
                target = "Ditarik"
            elif status in {"Diterima", "Direservasi", "Crossmatch", "Siap Diserahkan", "Diserahkan", "Ditransfusikan"}:
                target = "Karantina"
            else:
                target = None
            if target:
                ctx = unit_contexts[unit["unit_number"]]
                _transition_in_connection(
                    connection, unit["unit_number"], target, actor,
                    f"Recall donor {donor_code}: {reason}",
                    ctx["order_code"] if ctx else None, ctx["patient_name"] if ctx else None,
                )
        return {"recall_id": recall_id, "units": unit_ids, "orders": order_ids}


def list_diagrams(markdown_path: Path | None = None) -> list[dict[str, str]]:
    import re

    path = markdown_path or APP_DIR / "flowchart_bdrs.md"
    text = path.read_text(encoding="utf-8")
    matches = re.findall(
        r"## (Diagram \d+[^\n]*)\n\n(.*?)\n\n```mermaid\n(.*?)\n```", text, re.S
    )
    return [{"title": title.strip(), "purpose": purpose.strip(), "chart": chart.strip()}
            for title, purpose, chart in matches]

