"""Penyimpanan data dan aturan alur kerja BDRS Blood Tracking System.

Modul ini adalah "backend" aplikasi: semua validasi, aturan status kantong,
otorisasi per role, audit trail, dan notifikasi ada di sini. Antarmuka
Streamlit (simrs.py) hanya memanggil fungsi di modul ini, sehingga aturan
tidak bisa dilewati hanya dengan menyembunyikan tombol (SEC-02).

Prinsip utama: satu kantong = satu identitas = satu riwayat.
"""

from __future__ import annotations

import contextlib
import csv
import hashlib
import hmac
import io
import json
import os
import random
import re
import secrets
import sqlite3
from collections.abc import Iterator, Sequence
from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.environ.get("SIMRS_DB_PATH", APP_DIR / "bdrs_tracking.db"))
PASSWORD_ITERATIONS = 310_000
DEMO_PASSWORD = "Demo1234"
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15

# --------------------------------------------------------------------------
# Master data
# --------------------------------------------------------------------------
ROLE_ADMIN = "Admin"
ROLE_KEPALA = "Kepala Bank Darah"
ROLE_PETUGAS = "Petugas BDRS"
ROLE_DOKTER = "Dokter"
ROLE_PERAWAT = "Perawat"
ROLE_UNIT = "Unit Layanan"
ROLE_PMI = "UTD PMI"
ROLES = [ROLE_ADMIN, ROLE_KEPALA, ROLE_PETUGAS, ROLE_DOKTER, ROLE_PERAWAT, ROLE_UNIT, ROLE_PMI]
WARD_ROLES = {ROLE_DOKTER, ROLE_PERAWAT, ROLE_UNIT}
BDRS_ROLES = (ROLE_PETUGAS, ROLE_KEPALA)

SERVICE_UNITS = ["Instalasi Bedah Sentral", "Bangsal Ortopedi", "ICU", "IGD"]
SUPPLIERS = ["UTD PMI Kota (dummy)", "UTD PMI Provinsi (dummy)"]
LOCATIONS = [
    "Rak karantina",
    "Blood bank refrigerator 1 · Rak A",
    "Blood bank refrigerator 1 · Rak B",
    "Blood bank refrigerator 2 · Rak A",
    "Platelet agitator",
    "Freezer plasma −30 °C",
]
QUARANTINE_LOCATION = LOCATIONS[0]
COMPONENTS = {
    "WB": "Whole Blood",
    "PRC": "Packed Red Cells",
    "TC": "Thrombocyte Concentrate",
    "FFP": "Fresh Frozen Plasma",
    "Cryo": "Cryoprecipitate",
}
DEFAULT_LOCATION = {
    "WB": LOCATIONS[1],
    "PRC": LOCATIONS[1],
    "TC": LOCATIONS[4],
    "FFP": LOCATIONS[5],
    "Cryo": LOCATIONS[5],
}
ABO_GROUPS = ["A", "B", "AB", "O"]
RHESUS = ["+", "-"]
BLOOD_GROUPS = ["A+", "B+", "O+", "AB+", "A-", "B-", "O-", "AB-"]
PRIORITIES = ["Biasa", "CITO"]

# Status kantong (blueprint: siklus status unit darah)
KARANTINA = "Karantina"
TERSEDIA = "Tersedia"
CROSSMATCH = "Dalam crossmatch"
SIAP = "Siap keluar"
DIKELUARKAN = "Dikeluarkan"
DITRANSFUSIKAN = "Ditransfusikan"
DIKEMBALIKAN = "Dikembalikan"
TIDAK_LAYAK = "Tidak layak"
DIMUSNAHKAN = "Dimusnahkan"
DIBLOKIR = "Diblokir (recall)"
DIRETUR = "Diretur ke UTD"
UNIT_STATUSES = [
    KARANTINA, TERSEDIA, CROSSMATCH, SIAP, DIKELUARKAN, DITRANSFUSIKAN,
    DIKEMBALIKAN, TIDAK_LAYAK, DIBLOKIR, DIMUSNAHKAN, DIRETUR,
]
FINAL_STATUSES = {DITRANSFUSIKAN, DIMUSNAHKAN, DIRETUR}
IN_STORAGE_STATUSES = (KARANTINA, TERSEDIA, CROSSMATCH, SIAP, DIKEMBALIKAN)

# Setiap modul hanya boleh memindahkan kantong ke status tertentu.
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    KARANTINA: {TERSEDIA, TIDAK_LAYAK, DIBLOKIR, DIMUSNAHKAN},
    TERSEDIA: {CROSSMATCH, DIBLOKIR, DIMUSNAHKAN},
    CROSSMATCH: {SIAP, TERSEDIA, DIBLOKIR, DIMUSNAHKAN},
    SIAP: {DIKELUARKAN, TERSEDIA, DIBLOKIR, DIMUSNAHKAN},
    DIKELUARKAN: {DITRANSFUSIKAN, DIKEMBALIKAN},
    DIKEMBALIKAN: {TERSEDIA, DIBLOKIR, DIMUSNAHKAN, DIRETUR},
    TIDAK_LAYAK: {DIMUSNAHKAN, DIRETUR},
    DIBLOKIR: {DIMUSNAHKAN, DIRETUR},
    DITRANSFUSIKAN: set(),
    DIMUSNAHKAN: set(),
    DIRETUR: set(),
}

# Status permintaan darah
REQ_MENUNGGU = "Menunggu verifikasi"
REQ_DISETUJUI = "Disetujui"
REQ_SIAP = "Siap diambil"
REQ_SELESAI = "Selesai"
REQ_DITOLAK = "Ditolak"
REQ_DIBATALKAN = "Dibatalkan"
REQUEST_STATUSES = [REQ_MENUNGGU, REQ_DISETUJUI, REQ_SIAP, REQ_SELESAI, REQ_DITOLAK, REQ_DIBATALKAN]
REQ_CLOSED = {REQ_SELESAI, REQ_DITOLAK, REQ_DIBATALKAN}

SAMPLE_BELUM = "Belum diambil"
SAMPLE_DIKIRIM = "Dikirim"
SAMPLE_DITERIMA = "Diterima"
SAMPLE_ULANG = "Ditolak - ambil ulang"
SAMPLE_DISCREPANCY = "Discrepancy - ambil ulang"

EXAM_CHECKLIST = [
    "Tidak tampak hemolisis",
    "Kantong utuh, tidak bocor, segel baik",
    "Tidak tampak bekuan / gumpalan",
    "Label terbaca dan tanggal kedaluwarsa sesuai",
    "Dokumen hasil uji saring IMS dari UTD tersedia",
]
SAMPLE_CRITERIA = [
    "Tidak hemolisis",
    "Label & identitas pasien cocok dengan formulir",
    "Volume sampel cukup",
    "Jenis tabung sesuai",
]
ISSUE_CHECKLIST = [
    "Identitas pasien pada formulir sesuai dengan label hasil crossmatch",
    "Golongan dan rhesus kantong sesuai dengan golongan pasien",
    "Kondisi kantong baik saat diserahkan",
]
RECHECK_CHECKLIST = [
    "Segel dan kantong utuh",
    "Tidak ada perubahan warna / hemolisis",
    "Rantai dingin selama di luar penyimpanan terjaga",
]
CANCEL_REASONS = [
    "Order dibatalkan dokter",
    "Pasien pulang",
    "Pasien meninggal",
    "Kebutuhan klinis selesai",
]
DISPOSAL_METHODS = [
    "Insinerasi (limbah medis)",
    "Autoklaf lalu limbah medis",
    "Diserahkan ke pihak ketiga berizin",
]
REACTION_SEVERITY = ["Ringan", "Sedang", "Berat"]
REACTION_CLASSES = [
    "Reaksi febris non-hemolitik",
    "Reaksi alergi",
    "Reaksi hemolitik akut",
    "TRALI (dugaan)",
    "TACO (dugaan)",
    "Infeksi menular lewat transfusi (dugaan)",
    "Lainnya / tidak terklasifikasi",
]
IMPUTABILITY = ["Pasti", "Kemungkinan besar", "Mungkin", "Kecil kemungkinan", "Tidak terkait"]
VITAL_FIELDS = ["Tekanan darah", "Nadi (x/menit)", "Suhu (°C)", "Respirasi (x/menit)"]

SETTINGS_DEFAULT: dict[str, int] = {
    "low_stock_threshold": 3,
    "near_expiry_days": 3,
    "quarantine_alert_hours": 24,
    "shelf_life_warning_pct": 75,
    "sample_validity_hours": 72,
    "max_out_of_storage_minutes": 30,
}
SETTINGS_LABELS = {
    "low_stock_threshold": "Ambang stok menipis per golongan (kantong)",
    "near_expiry_days": "Peringatan mendekati kedaluwarsa (hari)",
    "quarantine_alert_hours": "Peringatan karantina belum diperiksa (jam)",
    "shelf_life_warning_pct": "Peringatan tersimpan lama (% umur simpan terpakai)",
    "sample_validity_hours": "Masa berlaku sampel pasien (jam)",
    "max_out_of_storage_minutes": "Batas waktu kantong di luar penyimpanan (menit)",
}
SETTINGS_RANGE = {
    "low_stock_threshold": (0, 100),
    "near_expiry_days": (1, 30),
    "quarantine_alert_hours": (1, 240),
    "shelf_life_warning_pct": (10, 99),
    "sample_validity_hours": (1, 240),
    "max_out_of_storage_minutes": (1, 240),
}

# --------------------------------------------------------------------------
# Hak akses (otorisasi diterapkan di backend)
# --------------------------------------------------------------------------
PERMISSIONS: dict[str, set[str]] = {
    "unit.receive": {ROLE_PETUGAS},
    "unit.examine": {ROLE_PETUGAS},
    "unit.move": {ROLE_PETUGAS},
    "request.create": {ROLE_DOKTER, ROLE_UNIT},
    "request.decide": {ROLE_PETUGAS, ROLE_KEPALA},
    "request.cancel": {ROLE_DOKTER, ROLE_UNIT, ROLE_PETUGAS, ROLE_KEPALA},
    "request.transfer": {ROLE_DOKTER, ROLE_UNIT, ROLE_PETUGAS},
    "sample.collect": {ROLE_PERAWAT},
    "sample.decide": {ROLE_PETUGAS},
    "crossmatch.record": {ROLE_PETUGAS},
    "emergency.release": {ROLE_PETUGAS},
    "unit.issue": {ROLE_PETUGAS},
    "transfusion.record": {ROLE_PERAWAT},
    "unit.return": {ROLE_PERAWAT, ROLE_UNIT},
    "reaction.report": {ROLE_PERAWAT, ROLE_DOKTER},
    "reaction.review": {ROLE_PETUGAS, ROLE_KEPALA},
    "unit.recheck": {ROLE_PETUGAS},
    "disposal.propose": {ROLE_PETUGAS},
    "disposal.approve": {ROLE_KEPALA},
    "supply.request": {ROLE_PETUGAS, ROLE_KEPALA},
    "supply.respond": {ROLE_PMI},
    "manifest.create": {ROLE_PMI},
    "manifest.receive": {ROLE_PETUGAS},
    "retur.create": {ROLE_PETUGAS},
    "retur.confirm": {ROLE_PMI},
    "recall.issue": {ROLE_PMI},
    "trace.view": {ROLE_PETUGAS, ROLE_KEPALA, ROLE_ADMIN},
    "report.view": {ROLE_PETUGAS, ROLE_KEPALA, ROLE_ADMIN},
    "audit.view": {ROLE_ADMIN, ROLE_KEPALA},
    "users.manage": {ROLE_ADMIN},
    "settings.manage": {ROLE_KEPALA, ROLE_ADMIN},
    "suhu.record": {ROLE_PETUGAS, ROLE_KEPALA},
}
PERMISSION_LABELS = {
    "unit.receive": "Input penerimaan darah",
    "unit.examine": "Catat pemeriksaan",
    "request.create": "Buat permintaan darah",
    "request.decide": "Setujui / tolak permintaan",
    "request.cancel": "Batalkan permintaan",
    "sample.collect": "Ambil & kirim sampel pasien",
    "sample.decide": "Terima / tolak sampel",
    "crossmatch.record": "Catat crossmatch",
    "emergency.release": "Pelepasan darurat (CITO)",
    "unit.issue": "Keluarkan darah",
    "transfusion.record": "Mulai / selesai transfusi",
    "unit.return": "Catat pengembalian dari ruangan",
    "reaction.report": "Laporkan reaksi transfusi",
    "reaction.review": "Investigasi hemovigilans",
    "unit.recheck": "Cek ulang kantong kembali",
    "disposal.propose": "Ajukan pemusnahan",
    "disposal.approve": "Setujui pemusnahan",
    "supply.request": "Minta stok ke UTD",
    "supply.respond": "Tanggapi permintaan stok (UTD)",
    "manifest.create": "Input manifest pengiriman (UTD)",
    "manifest.receive": "Terima kiriman UTD",
    "retur.create": "Ajukan retur ke UTD",
    "retur.confirm": "Setujui retur (UTD)",
    "recall.issue": "Terbitkan recall (UTD)",
    "report.view": "Laporan & ekspor",
    "audit.view": "Lihat audit log",
    "users.manage": "Kelola pengguna & hak akses",
    "settings.manage": "Atur ambang peringatan",
    "suhu.record": "Catat suhu penyimpanan",
}

SYSTEM_ACTOR = {"id": 0, "username": "sistem", "full_name": "Sistem", "role": "Sistem", "service_unit": None}

DEMO_ACCOUNTS = [
    # username, nama lengkap, role, unit / organisasi
    ("admin", "Rina Kartika", ROLE_ADMIN, None),
    ("hendra", "dr. Hendra Wijaya", ROLE_KEPALA, None),
    ("dimas", "Dimas Prasetyo", ROLE_PETUGAS, None),
    ("sari", "Sari Wulandari", ROLE_PETUGAS, None),
    ("arif", "dr. Arif Nugroho, Sp.OT", ROLE_DOKTER, "Instalasi Bedah Sentral"),
    ("lina", "dr. Lina Marlina, Sp.PD", ROLE_DOKTER, "Bangsal Ortopedi"),
    ("maya", "Ns. Maya Lestari", ROLE_PERAWAT, "Instalasi Bedah Sentral"),
    ("bayu", "Ns. Bayu Saputra", ROLE_PERAWAT, "Bangsal Ortopedi"),
    ("ibs", "Admin Unit Bedah Sentral", ROLE_UNIT, "Instalasi Bedah Sentral"),
    ("bangsal", "Admin Unit Bangsal Ortopedi", ROLE_UNIT, "Bangsal Ortopedi"),
    ("pmi", "Petugas UTD PMI Kota", ROLE_PMI, "UTD PMI Kota (dummy)"),
]


class WorkflowError(ValueError):
    """Tindakan ditolak oleh aturan sistem. Pesannya aman ditampilkan ke pengguna."""


# --------------------------------------------------------------------------
# Waktu (bisa "dibekukan" untuk membuat data contoh dan pengujian)
# --------------------------------------------------------------------------
_CLOCK: datetime | None = None
# Server (mis. Streamlit Cloud) berjalan di UTC, jadi zona waktu dipatok ke WIB.
APP_TZ = ZoneInfo("Asia/Jakarta")


def now() -> datetime:
    """Waktu saat ini di WIB (naive, agar tetap kompatibel dengan data tersimpan)."""
    return (_CLOCK or datetime.now(APP_TZ).replace(tzinfo=None)).replace(microsecond=0)


def today() -> date:
    return now().date()


@contextlib.contextmanager
def frozen_clock(moment: datetime) -> Iterator[None]:
    global _CLOCK
    previous = _CLOCK
    _CLOCK = moment
    try:
        yield
    finally:
        _CLOCK = previous


def ts(moment: datetime | None = None) -> str:
    return (moment or now()).strftime("%Y-%m-%d %H:%M:%S")


def parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.strptime(value[:19], "%Y-%m-%d %H:%M:%S")


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def days_left(expiry: Any) -> int:
    return (_as_date(expiry) - today()).days


def is_expired(unit: dict | sqlite3.Row) -> bool:
    return days_left(unit["expiry_date"]) < 0


def shelf_life_used_pct(unit: dict | sqlite3.Row) -> int:
    start = _as_date(unit["collection_date"])
    end = _as_date(unit["expiry_date"])
    total = max((end - start).days, 1)
    used = (today() - start).days
    return max(0, min(100, round(used * 100 / total)))


def normalize_id(value: str | None) -> str:
    return (value or "").strip().upper()


# --------------------------------------------------------------------------
# Database
# --------------------------------------------------------------------------
@contextlib.contextmanager
def connect_db() -> Iterator[sqlite3.Connection]:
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


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS settings(
    key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_by TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL,
    service_unit TEXT,
    password_hash TEXT NOT NULL,
    must_change_password INTEGER NOT NULL DEFAULT 1,
    is_active INTEGER NOT NULL DEFAULT 1,
    failed_attempts INTEGER NOT NULL DEFAULT 0,
    locked_until TEXT,
    created_at TEXT NOT NULL,
    last_login_at TEXT);
CREATE TABLE IF NOT EXISTS patients(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    mrn TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    birth_date TEXT,
    abo_history TEXT,
    rh_history TEXT,
    created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS blood_units(
    unit_id TEXT PRIMARY KEY,
    bag_number TEXT NOT NULL UNIQUE,
    supplier TEXT NOT NULL,
    donor_code TEXT,
    abo TEXT NOT NULL,
    rhesus TEXT NOT NULL,
    component TEXT NOT NULL,
    volume_ml INTEGER NOT NULL,
    collection_date TEXT NOT NULL,
    received_at TEXT NOT NULL,
    expiry_date TEXT NOT NULL,
    location TEXT NOT NULL,
    temperature REAL,
    status TEXT NOT NULL,
    allocated_request_id TEXT,
    manifest_id TEXT,
    recall_flag INTEGER NOT NULL DEFAULT 0,
    received_by TEXT NOT NULL,
    notes TEXT);
CREATE TABLE IF NOT EXISTS unit_events(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    unit_id TEXT NOT NULL REFERENCES blood_units(unit_id),
    at TEXT NOT NULL,
    actor TEXT NOT NULL,
    role TEXT NOT NULL,
    action TEXT NOT NULL,
    from_status TEXT,
    to_status TEXT,
    notes TEXT);
CREATE TRIGGER IF NOT EXISTS unit_events_no_update BEFORE UPDATE ON unit_events
BEGIN SELECT RAISE(ABORT, 'Log tracking bersifat append-only'); END;
CREATE TRIGGER IF NOT EXISTS unit_events_no_delete BEFORE DELETE ON unit_events
BEGIN SELECT RAISE(ABORT, 'Log tracking bersifat append-only'); END;
CREATE TABLE IF NOT EXISTS examinations(
    id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, examiner TEXT NOT NULL,
    abo_match INTEGER, rh_match INTEGER, checklist TEXT, result TEXT NOT NULL,
    notes TEXT, examined_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS blood_requests(
    id TEXT PRIMARY KEY,
    patient_id INTEGER NOT NULL REFERENCES patients(id),
    service_unit TEXT NOT NULL,
    requesting_doctor TEXT NOT NULL,
    diagnosis TEXT,
    abo TEXT NOT NULL, rhesus TEXT NOT NULL, component TEXT NOT NULL,
    quantity INTEGER NOT NULL, priority TEXT NOT NULL, needed_date TEXT NOT NULL,
    indication TEXT NOT NULL, lab_value TEXT, consent INTEGER NOT NULL,
    status TEXT NOT NULL, sample_status TEXT NOT NULL, investigation TEXT,
    created_by TEXT NOT NULL, created_at TEXT NOT NULL,
    decided_by TEXT, decided_at TEXT, reject_reason TEXT, cancel_reason TEXT);
CREATE TABLE IF NOT EXISTS samples(
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL, collected_by TEXT NOT NULL,
    collected_at TEXT NOT NULL, status TEXT NOT NULL, criteria TEXT,
    tested_abo TEXT, tested_rh TEXT, reason TEXT, received_by TEXT, received_at TEXT);
CREATE TABLE IF NOT EXISTS crossmatches(
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL, unit_id TEXT NOT NULL,
    method TEXT NOT NULL, result TEXT NOT NULL, notes TEXT,
    emergency INTEGER NOT NULL DEFAULT 0, dpjp TEXT, emergency_reason TEXT,
    tested_by TEXT NOT NULL, started_at TEXT NOT NULL, tested_at TEXT);
CREATE TABLE IF NOT EXISTS distributions(
    id TEXT PRIMARY KEY, request_id TEXT NOT NULL, unit_id TEXT NOT NULL,
    service_unit TEXT NOT NULL, received_by_name TEXT NOT NULL, issued_by TEXT NOT NULL,
    verification TEXT, notes TEXT, issued_at TEXT NOT NULL, outcome TEXT NOT NULL,
    outcome_at TEXT, outcome_by TEXT, return_reason TEXT, minutes_out INTEGER,
    condition_ok INTEGER);
CREATE TABLE IF NOT EXISTS transfusions(
    id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, request_id TEXT NOT NULL,
    nurse TEXT NOT NULL, second_verifier TEXT NOT NULL, started_at TEXT NOT NULL,
    vitals_pre TEXT, vitals_15 TEXT, vitals_post TEXT, finished_at TEXT,
    status TEXT NOT NULL, notes TEXT);
CREATE TABLE IF NOT EXISTS reactions(
    id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, request_id TEXT, service_unit TEXT,
    reported_by TEXT NOT NULL, reported_at TEXT NOT NULL, symptoms TEXT NOT NULL,
    severity TEXT NOT NULL, actions TEXT, status TEXT NOT NULL,
    classification TEXT, imputability TEXT, reported_to_utd INTEGER NOT NULL DEFAULT 0,
    conclusion TEXT, reviewed_by TEXT, reviewed_at TEXT);
CREATE TABLE IF NOT EXISTS disposals(
    id TEXT PRIMARY KEY, unit_id TEXT NOT NULL, reason TEXT NOT NULL,
    report_number TEXT NOT NULL, witness TEXT NOT NULL, method TEXT NOT NULL,
    status TEXT NOT NULL, requested_by TEXT NOT NULL, requested_at TEXT NOT NULL,
    decided_by TEXT, decided_at TEXT, decision_note TEXT);
CREATE TABLE IF NOT EXISTS supply_requests(
    id TEXT PRIMARY KEY, supplier TEXT NOT NULL, abo TEXT NOT NULL, rhesus TEXT NOT NULL,
    component TEXT NOT NULL, quantity INTEGER NOT NULL, priority TEXT NOT NULL, notes TEXT,
    status TEXT NOT NULL, created_by TEXT NOT NULL, created_at TEXT NOT NULL,
    responded_by TEXT, responded_at TEXT, response_note TEXT);
CREATE TABLE IF NOT EXISTS manifests(
    id TEXT PRIMARY KEY, supplier TEXT NOT NULL, supply_request_id TEXT,
    courier TEXT, document_number TEXT, status TEXT NOT NULL,
    sent_by TEXT NOT NULL, sent_at TEXT NOT NULL, received_by TEXT, received_at TEXT,
    transport_temp REAL, notes TEXT);
CREATE TABLE IF NOT EXISTS manifest_items(
    id INTEGER PRIMARY KEY AUTOINCREMENT, manifest_id TEXT NOT NULL,
    bag_number TEXT NOT NULL, donor_code TEXT, abo TEXT NOT NULL, rhesus TEXT NOT NULL,
    component TEXT NOT NULL, volume_ml INTEGER NOT NULL, collection_date TEXT NOT NULL,
    expiry_date TEXT NOT NULL, status TEXT NOT NULL, unit_id TEXT, reject_reason TEXT);
CREATE TABLE IF NOT EXISTS returns_to_utd(
    id TEXT PRIMARY KEY, supplier TEXT NOT NULL, unit_id TEXT, bag_number TEXT NOT NULL,
    reason TEXT NOT NULL, report_number TEXT, status TEXT NOT NULL,
    created_by TEXT NOT NULL, created_at TEXT NOT NULL,
    decided_by TEXT, decided_at TEXT, decision_note TEXT);
CREATE TABLE IF NOT EXISTS recalls(
    id TEXT PRIMARY KEY, supplier TEXT NOT NULL, donor_code TEXT, bag_numbers TEXT,
    reason TEXT NOT NULL, issued_by TEXT NOT NULL, issued_at TEXT NOT NULL, affected TEXT);
CREATE TABLE IF NOT EXISTS notifications(
    id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, kind TEXT NOT NULL,
    title TEXT NOT NULL, body TEXT, roles TEXT NOT NULL, service_unit TEXT,
    page TEXT, ref TEXT, dedup_key TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS notification_reads(
    notification_id INTEGER NOT NULL, user_id INTEGER NOT NULL, read_at TEXT NOT NULL,
    PRIMARY KEY(notification_id, user_id));
CREATE TABLE IF NOT EXISTS audit_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL,
    username TEXT, role TEXT NOT NULL, action TEXT NOT NULL, entity TEXT,
    entity_id TEXT, details TEXT);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit_log
BEGIN SELECT RAISE(ABORT, 'Audit log bersifat append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit_log
BEGIN SELECT RAISE(ABORT, 'Audit log bersifat append-only'); END;
CREATE INDEX IF NOT EXISTS idx_units_status ON blood_units(status);
CREATE INDEX IF NOT EXISTS idx_units_alloc ON blood_units(allocated_request_id);
CREATE INDEX IF NOT EXISTS idx_events_unit ON unit_events(unit_id);
CREATE INDEX IF NOT EXISTS idx_xm_request ON crossmatches(request_id);
CREATE INDEX IF NOT EXISTS idx_ds_request ON distributions(request_id);
CREATE INDEX IF NOT EXISTS idx_req_unit ON blood_requests(service_unit);
"""


def init_db(seed: bool = True) -> None:
    """Membuat tabel dan, bila database baru, mengisi data contoh (dummy)."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with connect_db() as connection:
        existing = {row[1] for row in connection.execute("PRAGMA table_info(users)")}
        if existing and "full_name" not in existing:
            raise RuntimeError(
                f"File database {DB_PATH} memakai skema versi lama. Hapus file itu atau "
                "atur SIMRS_DB_PATH ke file baru, lalu jalankan ulang."
            )
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(SCHEMA)
        for key, value in SETTINGS_DEFAULT.items():
            connection.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES(?, ?)", (key, str(value))
            )
        # Hanya satu proses/tab yang boleh mengisi data contoh.
        claimed = connection.execute(
            "INSERT OR IGNORE INTO meta(key, value) VALUES('seed', ?)", (ts(),)
        ).rowcount
    if claimed:
        if seed:
            _seed_demo()
        else:
            _create_demo_users()


# --------------------------------------------------------------------------
# Utilitas internal
# --------------------------------------------------------------------------
def _rows(cursor: sqlite3.Cursor) -> list[dict[str, Any]]:
    return [dict(row) for row in cursor.fetchall()]


def fetch_all(sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
    with connect_db() as connection:
        return _rows(connection.execute(sql, tuple(params)))


def fetch_one(sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
    with connect_db() as connection:
        row = connection.execute(sql, tuple(params)).fetchone()
        return dict(row) if row else None


def _next_id(connection: sqlite3.Connection, name: str, prefix: str, width: int = 4) -> str:
    connection.execute("INSERT OR IGNORE INTO counters(name, value) VALUES(?, 0)", (name,))
    value = connection.execute(
        "UPDATE counters SET value = value + 1 WHERE name = ? RETURNING value", (name,)
    ).fetchone()[0]
    return f"{prefix}{value:0{width}d}"


def _settings(connection: sqlite3.Connection) -> dict[str, int]:
    values = dict(SETTINGS_DEFAULT)
    for row in connection.execute("SELECT key, value FROM settings"):
        if row["key"] in values:
            values[row["key"]] = int(row["value"])
    return values


def get_settings() -> dict[str, int]:
    with connect_db() as connection:
        return _settings(connection)


def can(actor: dict | None, permission: str) -> bool:
    return bool(actor) and actor.get("role") in PERMISSIONS.get(permission, set())


def _require(actor: dict, permission: str) -> None:
    if not can(actor, permission):
        raise WorkflowError("Akses ditolak: peran Anda tidak berwenang melakukan tindakan ini.")


def _require_scope(actor: dict, service_unit: str) -> None:
    if actor.get("role") in WARD_ROLES and actor.get("service_unit") != service_unit:
        raise WorkflowError("Data ini milik unit layanan lain.")


def _require_supplier(actor: dict, supplier: str) -> None:
    if actor.get("role") == ROLE_PMI and actor.get("service_unit") != supplier:
        raise WorkflowError("Data ini milik UTD lain.")


def _audit(
    connection: sqlite3.Connection,
    actor: dict,
    action: str,
    entity: str = "",
    entity_id: str = "",
    details: str = "",
) -> None:
    connection.execute(
        """INSERT INTO audit_log(at, actor, username, role, action, entity, entity_id, details)
           VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
        (ts(), actor["full_name"], actor.get("username"), actor["role"], action, entity, entity_id, details),
    )


def _event(
    connection: sqlite3.Connection,
    unit_id: str,
    actor: dict,
    action: str,
    from_status: str | None = None,
    to_status: str | None = None,
    notes: str = "",
) -> None:
    connection.execute(
        """INSERT INTO unit_events(unit_id, at, actor, role, action, from_status, to_status, notes)
           VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
        (unit_id, ts(), actor["full_name"], actor["role"], action, from_status, to_status, notes),
    )


def _notify(
    connection: sqlite3.Connection,
    kind: str,
    title: str,
    body: str = "",
    roles: Sequence[str] = BDRS_ROLES,
    service_unit: str | None = None,
    page: str | None = None,
    ref: str | None = None,
    dedup: str | None = None,
) -> None:
    connection.execute(
        """INSERT OR IGNORE INTO notifications(created_at, kind, title, body, roles, service_unit, page, ref, dedup_key)
           VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (ts(), kind, title, body, ",".join(roles), service_unit, page, ref, dedup),
    )


def _notify_ward(connection: sqlite3.Connection, service_unit: str, kind: str, title: str, body: str = "",
                 page: str = "permintaan", ref: str | None = None) -> None:
    _notify(connection, kind, title, body, (ROLE_DOKTER, ROLE_PERAWAT, ROLE_UNIT), service_unit, page, ref)


def _get_unit(connection: sqlite3.Connection, unit_id: str) -> sqlite3.Row:
    row = connection.execute(
        "SELECT * FROM blood_units WHERE unit_id = ?", (normalize_id(unit_id),)
    ).fetchone()
    if row is None:
        raise WorkflowError(f"Unit {unit_id} tidak ditemukan.")
    return row


def _get_request(connection: sqlite3.Connection, request_id: str) -> sqlite3.Row:
    row = connection.execute(
        """SELECT r.*, p.name AS patient_name, p.mrn, p.abo_history, p.rh_history
           FROM blood_requests r JOIN patients p ON p.id = r.patient_id WHERE r.id = ?""",
        (normalize_id(request_id),),
    ).fetchone()
    if row is None:
        raise WorkflowError(f"Permintaan {request_id} tidak ditemukan.")
    return row


def _set_status(
    connection: sqlite3.Connection,
    unit: sqlite3.Row | dict,
    to_status: str,
    actor: dict,
    action: str,
    notes: str = "",
    **fields: Any,
) -> None:
    from_status = unit["status"]
    if to_status not in ALLOWED_TRANSITIONS.get(from_status, set()):
        raise WorkflowError(f"Perubahan status {from_status} → {to_status} tidak diizinkan.")
    values = {"status": to_status, **fields}
    assignments = ", ".join(f"{column} = ?" for column in values)
    connection.execute(
        f"UPDATE blood_units SET {assignments} WHERE unit_id = ?", (*values.values(), unit["unit_id"])
    )
    _event(connection, unit["unit_id"], actor, action, from_status, to_status, notes)


def _validate_vitals(vitals: dict[str, Any], label: str) -> str:
    missing = [field for field in VITAL_FIELDS if not str(vitals.get(field, "")).strip()]
    if missing:
        raise WorkflowError(f"Tanda vital {label} wajib diisi lengkap: {', '.join(missing)}.")
    return json.dumps({field: str(vitals[field]).strip() for field in VITAL_FIELDS}, ensure_ascii=False)


# --------------------------------------------------------------------------
# Pengguna & autentikasi
# --------------------------------------------------------------------------
def _hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def _password_matches(password: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def validate_password(password: str) -> None:
    if len(password) < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise WorkflowError("Kata sandi baru minimal 8 karakter dan harus berisi huruf serta angka.")


def public_user(row: sqlite3.Row | dict) -> dict[str, Any]:
    return {
        key: row[key]
        for key in ("id", "username", "full_name", "role", "service_unit", "must_change_password")
    }


def authenticate(username: str, password: str) -> dict[str, Any]:
    """Login. Mengembalikan data pengguna atau melempar WorkflowError dengan pesan netral."""
    username = (username or "").strip().lower()
    if not username or not password:
        raise WorkflowError("Username dan kata sandi wajib diisi.")
    failed = False
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if row is None:
            _password_matches(password, _hash_password("x"))  # samakan waktu respons
            raise WorkflowError("Username atau kata sandi salah.")
        if not row["is_active"]:
            raise WorkflowError("Akun nonaktif. Hubungi administrator.")
        locked_until = parse_ts(row["locked_until"])
        if locked_until and locked_until > now():
            raise WorkflowError(
                f"Akun terkunci sementara karena terlalu banyak percobaan gagal. Coba lagi setelah {locked_until:%H.%M}."
            )
        if not _password_matches(password, row["password_hash"]):
            attempts = row["failed_attempts"] + 1
            lock = ts(now() + timedelta(minutes=LOCK_MINUTES)) if attempts >= MAX_FAILED_LOGINS else None
            connection.execute(
                "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                (0 if lock else attempts, lock, row["id"]),
            )
            _audit(connection, public_user(row), "Login gagal", "user", username,
                   "Akun dikunci sementara" if lock else f"Percobaan ke-{attempts}")
            failed = True  # error dilempar setelah transaksi di-commit agar hitungan gagal tersimpan
    if failed:
        raise WorkflowError("Username atau kata sandi salah.")
    with connect_db() as connection:
        connection.execute(
            "UPDATE users SET failed_attempts = 0, locked_until = NULL, last_login_at = ? WHERE id = ?",
            (ts(), row["id"]),
        )
        _audit(connection, public_user(row), "Login", "user", username)
        return public_user(row)


def get_user(user_id: int) -> dict[str, Any] | None:
    row = fetch_one("SELECT * FROM users WHERE id = ?", (user_id,))
    return public_user(row) if row and row["is_active"] else None


def change_password(actor: dict, current_password: str, new_password: str, confirm: str) -> None:
    if new_password != confirm:
        raise WorkflowError("Ulangan kata sandi tidak sama dengan kata sandi baru.")
    validate_password(new_password)
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (actor["id"],)).fetchone()
        if row is None or not _password_matches(current_password, row["password_hash"]):
            raise WorkflowError("Kata sandi saat ini salah.")
        if current_password == new_password:
            raise WorkflowError("Kata sandi baru harus berbeda dari kata sandi lama.")
        connection.execute(
            "UPDATE users SET password_hash = ?, must_change_password = 0 WHERE id = ?",
            (_hash_password(new_password), actor["id"]),
        )
        _audit(connection, actor, "Ganti kata sandi", "user", actor["username"])


def request_password_reset(username_or_email: str) -> None:
    """Lupa kata sandi: diteruskan ke admin. Pesan ke pengguna selalu netral."""
    value = (username_or_email or "").strip()
    if not value:
        raise WorkflowError("Username atau e-mail wajib diisi.")
    with connect_db() as connection:
        _notify(
            connection, "Pengguna", "Permintaan reset kata sandi",
            f"Diminta untuk akun '{value[:40]}'. Verifikasi identitas sebelum mereset.",
            (ROLE_ADMIN,), page="pengguna", dedup=f"reset:{value.lower()}:{today()}",
        )
        _audit(connection, SYSTEM_ACTOR, "Permintaan reset kata sandi", "user", value[:40])


USERNAME_RE = re.compile(r"^[a-z0-9.]{3,20}$")


def _validate_user_fields(role: str, service_unit: str | None, full_name: str) -> str | None:
    if not full_name.strip():
        raise WorkflowError("Nama lengkap wajib diisi.")
    if role not in ROLES:
        raise WorkflowError("Role tidak dikenal.")
    if role in WARD_ROLES:
        if service_unit not in SERVICE_UNITS:
            raise WorkflowError("Unit kerja wajib dipilih untuk dokter, perawat, dan unit layanan.")
        return service_unit
    if role == ROLE_PMI:
        if service_unit not in SUPPLIERS:
            raise WorkflowError("Organisasi UTD wajib dipilih untuk akun UTD PMI.")
        return service_unit
    return None


def create_user(actor: dict, *, username: str, full_name: str, role: str,
                service_unit: str | None, temporary_password: str) -> None:
    _require(actor, "users.manage")
    username = username.strip().lower()
    if not USERNAME_RE.match(username):
        raise WorkflowError("Username 3–20 karakter: huruf kecil, angka, atau titik.")
    unit = _validate_user_fields(role, service_unit, full_name)
    validate_password(temporary_password)
    with connect_db() as connection:
        if connection.execute("SELECT 1 FROM users WHERE username = ?", (username,)).fetchone():
            raise WorkflowError("Username sudah dipakai.")
        connection.execute(
            """INSERT INTO users(username, full_name, role, service_unit, password_hash,
                   must_change_password, is_active, created_at) VALUES(?, ?, ?, ?, ?, 1, 1, ?)""",
            (username, full_name.strip(), role, unit, _hash_password(temporary_password), ts()),
        )
        _audit(connection, actor, "Tambah pengguna", "user", username, f"{role} · {unit or '-'}")


def update_user(actor: dict, user_id: int, *, full_name: str, role: str,
                service_unit: str | None, is_active: bool) -> None:
    _require(actor, "users.manage")
    unit = _validate_user_fields(role, service_unit, full_name)
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise WorkflowError("Pengguna tidak ditemukan.")
        if row["id"] == actor["id"] and (not is_active or role != row["role"]):
            raise WorkflowError("Tidak bisa menonaktifkan atau mengubah role akun sendiri.")
        connection.execute(
            "UPDATE users SET full_name = ?, role = ?, service_unit = ?, is_active = ? WHERE id = ?",
            (full_name.strip(), role, unit, int(is_active), user_id),
        )
        _audit(connection, actor, "Ubah pengguna", "user", row["username"],
               f"{role} · {unit or '-'} · {'aktif' if is_active else 'nonaktif'}")


def reset_user_password(actor: dict, user_id: int, temporary_password: str) -> None:
    _require(actor, "users.manage")
    validate_password(temporary_password)
    with connect_db() as connection:
        row = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if row is None:
            raise WorkflowError("Pengguna tidak ditemukan.")
        connection.execute(
            """UPDATE users SET password_hash = ?, must_change_password = 1,
                   failed_attempts = 0, locked_until = NULL WHERE id = ?""",
            (_hash_password(temporary_password), user_id),
        )
        _audit(connection, actor, "Reset kata sandi", "user", row["username"])


def update_settings(actor: dict, values: dict[str, int]) -> None:
    _require(actor, "settings.manage")
    with connect_db() as connection:
        for key, value in values.items():
            if key not in SETTINGS_DEFAULT:
                continue
            low, high = SETTINGS_RANGE[key]
            if not low <= int(value) <= high:
                raise WorkflowError(f"{SETTINGS_LABELS[key]} harus di antara {low} dan {high}.")
            connection.execute(
                "UPDATE settings SET value = ?, updated_by = ?, updated_at = ? WHERE key = ?",
                (str(int(value)), actor["full_name"], ts(), key),
            )
        _audit(connection, actor, "Ubah ambang peringatan", "settings", "",
               json.dumps(values, ensure_ascii=False))


def log_access(actor: dict, what: str) -> None:
    with connect_db() as connection:
        _audit(connection, actor, f"Membuka {what}", "akses", "")


# --------------------------------------------------------------------------
# Penerimaan & pemeriksaan
# --------------------------------------------------------------------------
BAG_RE = re.compile(r"^[A-Z0-9-]{4,20}$")


def parse_lines(text: str) -> list[str]:
    return [line.strip() for line in (text or "").replace(",", "\n").splitlines() if line.strip()]


def _validate_bags(connection: sqlite3.Connection, bags: Sequence[str]) -> list[str]:
    errors: list[str] = []
    cleaned = [normalize_id(bag) for bag in bags]
    if not cleaned:
        errors.append("Isi minimal satu nomor kantong.")
    seen: set[str] = set()
    for bag in cleaned:
        if not BAG_RE.match(bag):
            errors.append(f"Nomor kantong '{bag}' tidak valid (4–20 huruf/angka/strip).")
        if bag in seen:
            errors.append(f"Nomor kantong {bag} ganda dalam formulir.")
        seen.add(bag)
        if connection.execute("SELECT 1 FROM blood_units WHERE bag_number = ?", (bag,)).fetchone():
            errors.append(f"Nomor kantong {bag} sudah terdaftar di sistem.")
    return errors


def _create_unit(connection: sqlite3.Connection, actor: dict, data: dict[str, Any]) -> str:
    unit_id = _next_id(connection, "unit", f"BD-{now():%y%m%d}-")
    connection.execute(
        """INSERT INTO blood_units(unit_id, bag_number, supplier, donor_code, abo, rhesus, component,
               volume_ml, collection_date, received_at, expiry_date, location, temperature, status,
               manifest_id, received_by, notes)
           VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            unit_id, data["bag_number"], data["supplier"], data.get("donor_code") or None,
            data["abo"], data["rhesus"], data["component"], int(data["volume_ml"]),
            str(data["collection_date"]), data["received_at"], str(data["expiry_date"]),
            data["location"], data.get("temperature"), KARANTINA, data.get("manifest_id"),
            actor["full_name"], data.get("notes") or None,
        ),
    )
    _event(
        connection, unit_id, actor, "Penerimaan darah", None, KARANTINA,
        f"Dari {data['supplier']} · no. kantong {data['bag_number']} · lokasi {data['location']}",
    )
    return unit_id


def receive_units(
    actor: dict,
    *,
    supplier: str,
    bag_numbers: Sequence[str],
    abo: str,
    rhesus: str,
    component: str,
    volume_ml: int,
    collection_date: date,
    received_date: date,
    expiry_date: date,
    location: str = QUARANTINE_LOCATION,
    temperature: float | None = None,
    visual_ok: bool,
    notes: str = "",
    donor_codes: Sequence[str] | None = None,
) -> list[str]:
    """FR-01: satu formulir untuk banyak kantong (golongan, komponen, kedaluwarsa sama)."""
    _require(actor, "unit.receive")
    collection_date, received_date, expiry_date = (
        _as_date(collection_date), _as_date(received_date), _as_date(expiry_date)
    )
    with connect_db() as connection:
        errors = _validate_bags(connection, bag_numbers)
        if supplier not in SUPPLIERS:
            errors.append("Sumber / asal wajib dipilih.")
        if abo not in ABO_GROUPS or rhesus not in RHESUS or component not in COMPONENTS:
            errors.append("Golongan, rhesus, dan komponen wajib dipilih.")
        if not 1 <= int(volume_ml or 0) <= 1000:
            errors.append("Volume harus 1–1000 mL sesuai label.")
        if collection_date > received_date:
            errors.append("Tanggal pengambilan tidak boleh setelah tanggal diterima.")
        if received_date > today():
            errors.append("Tanggal diterima tidak boleh melewati hari ini.")
        if expiry_date <= received_date:
            errors.append("Tanggal kedaluwarsa harus setelah tanggal diterima.")
        if expiry_date < today():
            errors.append("Kantong sudah kedaluwarsa — penerimaan ditolak.")
        if location not in LOCATIONS:
            errors.append("Lokasi penyimpanan awal wajib dipilih.")
        if not visual_ok:
            errors.append("Konfirmasi cek visual kondisi fisik, segel, dan label wajib dicentang.")
        if errors:
            raise WorkflowError("\n".join(errors))
        received_at = f"{received_date} {now():%H:%M:%S}"
        codes = list(donor_codes or [])
        unit_ids = []
        for index, bag in enumerate(bag_numbers):
            unit_ids.append(_create_unit(connection, actor, {
                "bag_number": normalize_id(bag), "supplier": supplier,
                "donor_code": codes[index] if index < len(codes) else None,
                "abo": abo, "rhesus": rhesus, "component": component, "volume_ml": volume_ml,
                "collection_date": collection_date, "received_at": received_at,
                "expiry_date": expiry_date, "location": location, "temperature": temperature,
                "notes": notes,
            }))
        _notify(
            connection, "Pemeriksaan", f"{len(unit_ids)} kantong menunggu pemeriksaan",
            f"{abo}{rhesus} {component} dari {supplier}", (ROLE_PETUGAS,), page="pemeriksaan",
        )
        _audit(connection, actor, "Penerimaan darah", "unit", ", ".join(unit_ids),
               f"{len(unit_ids)} kantong {abo}{rhesus} {component} dari {supplier}")
        return unit_ids


def examine_unit(
    actor: dict,
    unit_id: str,
    *,
    abo_match: bool,
    rh_match: bool,
    checklist: dict[str, bool],
    result: str,
    notes: str = "",
    location: str | None = None,
) -> str:
    """FR-02: hanya hasil Layak dengan semua kriteria terpenuhi yang memindahkan kantong ke stok."""
    _require(actor, "unit.examine")
    if result not in ("Layak", "Tidak layak"):
        raise WorkflowError("Hasil pemeriksaan wajib dipilih.")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if unit["status"] != KARANTINA:
            raise WorkflowError("Hanya kantong berstatus Karantina yang bisa diperiksa.")
        if result == "Layak":
            failed = [item for item in EXAM_CHECKLIST if not checklist.get(item)]
            if not abo_match or not rh_match or failed:
                raise WorkflowError(
                    "Hasil Layak hanya bila golongan & rhesus sesuai label dan semua kriteria dicentang."
                )
            if is_expired(unit):
                raise WorkflowError("Kantong sudah kedaluwarsa dan tidak bisa dinyatakan layak.")
            location = location or DEFAULT_LOCATION[unit["component"]]
            if location not in LOCATIONS or location == QUARANTINE_LOCATION:
                raise WorkflowError("Pilih lokasi penyimpanan stok (bukan rak karantina).")
        elif not notes.strip():
            raise WorkflowError("Alasan wajib diisi bila hasil tidak layak.")
        exam_id = _next_id(connection, "exam", "EX-")
        connection.execute(
            """INSERT INTO examinations(id, unit_id, examiner, abo_match, rh_match, checklist, result, notes, examined_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (exam_id, unit["unit_id"], actor["full_name"], int(abo_match), int(rh_match),
             json.dumps(checklist, ensure_ascii=False), result, notes.strip(), ts()),
        )
        if result == "Layak":
            detail = "Seluruh kriteria terpenuhi" + (f" · {notes.strip()}" if notes.strip() else "")
            _set_status(connection, unit, TERSEDIA, actor, "Pemeriksaan: layak", f"{detail} · {exam_id}",
                        location=location)
            if location != unit["location"]:
                _event(connection, unit["unit_id"], actor, "Pindah lokasi", notes=f"{unit['location']} → {location}")
        else:
            _set_status(connection, unit, TIDAK_LAYAK, actor, "Pemeriksaan: tidak layak", f"{notes.strip()} · {exam_id}")
            _notify(connection, "Pemeriksaan", "Kantong tidak layak",
                    f"{unit['unit_id']} · {notes.strip()} · ajukan pemusnahan atau retur",
                    BDRS_ROLES, page="pemusnahan", ref=unit["unit_id"])
        _audit(connection, actor, f"Pemeriksaan {result.lower()}", "unit", unit["unit_id"], exam_id)
        return exam_id


def move_unit(actor: dict, unit_id: str, location: str) -> None:
    _require(actor, "unit.move")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if unit["status"] not in (KARANTINA, TERSEDIA, SIAP):
            raise WorkflowError("Pindah lokasi hanya untuk kantong Karantina, Tersedia, atau Siap keluar.")
        if location not in LOCATIONS or location == unit["location"]:
            raise WorkflowError("Pilih lokasi baru yang berbeda.")
        connection.execute("UPDATE blood_units SET location = ? WHERE unit_id = ?", (location, unit["unit_id"]))
        _event(connection, unit["unit_id"], actor, "Pindah lokasi", notes=f"{unit['location']} → {location}")
        _audit(connection, actor, "Pindah lokasi", "unit", unit["unit_id"], location)


def record_scan(actor: dict, unit_id: str, source: str = "halaman scan") -> None:
    """TC-11: aktivitas scan QR tercatat di jejak kantong."""
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        _event(connection, unit["unit_id"], actor, "QR dipindai", notes=f"Dibuka melalui {source}")


# --------------------------------------------------------------------------
# Permintaan darah & sampel
# --------------------------------------------------------------------------
def _request_progress(connection: sqlite3.Connection, request_id: str) -> dict[str, int]:
    allocated = connection.execute(
        "SELECT COUNT(*) FROM blood_units WHERE allocated_request_id = ? AND status = ?",
        (request_id, SIAP),
    ).fetchone()[0]
    in_test = connection.execute(
        """SELECT COUNT(*) FROM crossmatches x JOIN blood_units u ON u.unit_id = x.unit_id
           WHERE x.request_id = ? AND x.result = 'Dalam proses' AND u.status = ?""",
        (request_id, CROSSMATCH),
    ).fetchone()[0]
    issued = connection.execute(
        "SELECT COUNT(*) FROM distributions WHERE request_id = ? AND outcome != ?",
        (request_id, DIKEMBALIKAN),
    ).fetchone()[0]
    return {"allocated": allocated, "in_test": in_test, "issued": issued}


def request_progress(request_id: str) -> dict[str, int]:
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        progress = _request_progress(connection, request["id"])
        progress["quantity"] = request["quantity"]
        progress["remaining"] = max(
            request["quantity"] - progress["allocated"] - progress["issued"] - progress["in_test"], 0
        )
        return progress


def _refresh_request(connection: sqlite3.Connection, request_id: str, actor: dict) -> None:
    request = _get_request(connection, request_id)
    if request["status"] in (REQ_MENUNGGU, REQ_DITOLAK, REQ_DIBATALKAN):
        return
    progress = _request_progress(connection, request_id)
    if progress["issued"] >= request["quantity"]:
        new_status = REQ_SELESAI
    elif progress["allocated"] > 0 and progress["allocated"] + progress["issued"] >= request["quantity"]:
        new_status = REQ_SIAP
    else:
        new_status = REQ_DISETUJUI
    if new_status != request["status"]:
        connection.execute("UPDATE blood_requests SET status = ? WHERE id = ?", (new_status, request_id))
        _audit(connection, actor, f"Status permintaan → {new_status}", "request", request_id)
        if new_status == REQ_SIAP:
            _notify_ward(connection, request["service_unit"], "Crossmatch", f"{request_id} siap diambil",
                         f"{request['patient_name']} · {request['abo']}{request['rhesus']} {request['component']}"
                         f" × {request['quantity']} sudah kompatibel", ref=request_id)
            _notify(connection, "Distribusi", f"{request_id} siap dikeluarkan",
                    f"{request['patient_name']} · {request['service_unit']}", (ROLE_PETUGAS,),
                    page="distribusi", ref=request_id)


def available_stock(connection: sqlite3.Connection, abo: str, rhesus: str, component: str) -> int:
    return connection.execute(
        """SELECT COUNT(*) FROM blood_units WHERE status = ? AND abo = ? AND rhesus = ?
           AND component = ? AND expiry_date >= ? AND recall_flag = 0""",
        (TERSEDIA, abo, rhesus, component, str(today())),
    ).fetchone()[0]


def create_request(
    actor: dict,
    *,
    patient_name: str,
    mrn: str,
    birth_date: date | None = None,
    service_unit: str,
    doctor: str,
    diagnosis: str,
    abo: str,
    rhesus: str,
    component: str,
    quantity: int,
    priority: str,
    needed_date: date,
    indication: str,
    lab_value: str = "",
    consent: bool,
) -> str:
    """FR-04 + flowchart 1: order lengkap, indikasi jelas, dan informed consent tersedia."""
    _require(actor, "request.create")
    if actor["role"] in WARD_ROLES:
        service_unit = actor["service_unit"]
    if actor["role"] == ROLE_DOKTER:
        doctor = actor["full_name"]
    errors = []
    for label, value in (("Nama pasien", patient_name), ("No. rekam medis", mrn),
                         ("Dokter peminta", doctor), ("Diagnosis", diagnosis), ("Indikasi", indication)):
        if not str(value or "").strip():
            errors.append(f"{label} wajib diisi.")
    if service_unit not in SERVICE_UNITS:
        errors.append("Unit layanan wajib dipilih.")
    if abo not in ABO_GROUPS or rhesus not in RHESUS or component not in COMPONENTS:
        errors.append("Golongan, rhesus, dan komponen wajib dipilih.")
    if not 1 <= int(quantity or 0) <= 10:
        errors.append("Jumlah kantong harus 1–10.")
    if priority not in PRIORITIES:
        errors.append("Prioritas wajib dipilih.")
    if needed_date is None or _as_date(needed_date) < today():
        errors.append("Tanggal dibutuhkan tidak boleh lampau.")
    if not consent:
        errors.append("Informed consent transfusi wajib tersedia sebelum order diproses.")
    if errors:
        raise WorkflowError("\n".join(errors))
    mrn = normalize_id(mrn)
    with connect_db() as connection:
        patient = connection.execute("SELECT * FROM patients WHERE mrn = ?", (mrn,)).fetchone()
        if patient is None:
            patient_id = connection.execute(
                "INSERT INTO patients(mrn, name, birth_date, created_at) VALUES(?, ?, ?, ?)",
                (mrn, patient_name.strip(), str(birth_date) if birth_date else None, ts()),
            ).lastrowid
        else:
            if patient["name"].strip().lower() != patient_name.strip().lower():
                raise WorkflowError(
                    f"No. RM {mrn} sudah terdaftar atas nama lain. Periksa ulang identitas pasien."
                )
            patient_id = patient["id"]
        request_id = _next_id(connection, "request", "REQ-")
        connection.execute(
            """INSERT INTO blood_requests(id, patient_id, service_unit, requesting_doctor, diagnosis, abo,
                   rhesus, component, quantity, priority, needed_date, indication, lab_value, consent,
                   status, sample_status, created_by, created_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?)""",
            (request_id, patient_id, service_unit, doctor.strip(), diagnosis.strip(), abo, rhesus,
             component, int(quantity), priority, str(_as_date(needed_date)), indication.strip(),
             lab_value.strip(), REQ_MENUNGGU, SAMPLE_BELUM, actor["full_name"], ts()),
        )
        title = f"Permintaan baru{' CITO' if priority == 'CITO' else ''}: {request_id}"
        _notify(connection, "Permintaan", title,
                f"{patient_name.strip()} · {abo}{rhesus} {component} × {quantity} · {service_unit}",
                (ROLE_PETUGAS, ROLE_KEPALA), page="permintaan", ref=request_id)
        _notify_ward(connection, service_unit, "Sampel", f"Ambil sampel untuk {request_id}",
                     f"{patient_name.strip()} ({mrn}) · label di sisi pasien lalu kirim ke BDRS", page="sampel",
                     ref=request_id)
        _audit(connection, actor, "Buat permintaan", "request", request_id,
               f"{abo}{rhesus} {component} × {quantity} · {priority}")
        return request_id


def decide_request(actor: dict, request_id: str, *, approve: bool, form_complete: bool = False,
                   reason: str = "") -> None:
    _require(actor, "request.decide")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        if request["status"] != REQ_MENUNGGU:
            raise WorkflowError("Permintaan ini sudah diputuskan.")
        if approve and not form_complete:
            raise WorkflowError("Centang verifikasi bahwa formulir, indikasi, dan consent lengkap.")
        if not approve and not reason.strip():
            raise WorkflowError("Alasan penolakan wajib diisi.")
        status = REQ_DISETUJUI if approve else REQ_DITOLAK
        connection.execute(
            "UPDATE blood_requests SET status = ?, decided_by = ?, decided_at = ?, reject_reason = ? WHERE id = ?",
            (status, actor["full_name"], ts(), None if approve else reason.strip(), request["id"]),
        )
        body = (f"{request['patient_name']} · lanjut crossmatch setelah sampel diterima" if approve
                else f"Alasan: {reason.strip()}")
        _notify_ward(connection, request["service_unit"], "Permintaan",
                     f"{request['id']} {'disetujui' if approve else 'ditolak'}", body, ref=request["id"])
        if approve:
            stock = available_stock(connection, request["abo"], request["rhesus"], request["component"])
            if stock < request["quantity"]:
                _notify(connection, "Stok", f"Stok tidak cukup untuk {request['id']}",
                        f"Butuh {request['quantity']} {request['abo']}{request['rhesus']} {request['component']},"
                        f" tersedia {stock} · koordinasikan dengan UTD", BDRS_ROLES, page="pasokan",
                        ref=request["id"])
        _audit(connection, actor, "Setujui permintaan" if approve else "Tolak permintaan", "request",
               request["id"], reason.strip())


def collect_sample(actor: dict, request_id: str, *, identity_verified: bool, label_ok: bool,
                   collected_at: datetime | None = None) -> str:
    """Flowchart 1 & 5: sampel diambil dan dilabeli di sisi pasien."""
    _require(actor, "sample.collect")
    if not identity_verified or not label_ok:
        raise WorkflowError("Identitas pasien dan label belum cocok — batalkan sampel dan ambil ulang.")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        _require_scope(actor, request["service_unit"])
        if request["status"] in REQ_CLOSED:
            raise WorkflowError("Permintaan sudah ditutup.")
        if request["sample_status"] in (SAMPLE_DIKIRIM, SAMPLE_DITERIMA):
            raise WorkflowError("Sampel untuk permintaan ini sudah dikirim / diterima.")
        moment = collected_at or now()
        if moment > now():
            raise WorkflowError("Waktu pengambilan tidak boleh di masa depan.")
        sample_id = _next_id(connection, "sample", "SMP-")
        connection.execute(
            "INSERT INTO samples(id, request_id, collected_by, collected_at, status) VALUES(?, ?, ?, ?, ?)",
            (sample_id, request["id"], actor["full_name"], ts(moment), SAMPLE_DIKIRIM),
        )
        connection.execute("UPDATE blood_requests SET sample_status = ? WHERE id = ?", (SAMPLE_DIKIRIM, request["id"]))
        _notify(connection, "Sampel", f"Sampel masuk {sample_id}",
                f"{request['id']} · {request['patient_name']} · {request['service_unit']}",
                (ROLE_PETUGAS,), page="sampel", ref=sample_id)
        _audit(connection, actor, "Ambil & kirim sampel", "sample", sample_id, request["id"])
        return sample_id


def receive_sample(actor: dict, sample_id: str, *, criteria: dict[str, bool], tested_abo: str,
                   tested_rh: str, notes: str = "") -> str:
    """Flowchart 5: kelayakan sampel, masa berlaku, dan discrepancy terhadap riwayat golongan."""
    _require(actor, "sample.decide")
    with connect_db() as connection:
        sample = connection.execute("SELECT * FROM samples WHERE id = ?", (normalize_id(sample_id),)).fetchone()
        if sample is None:
            raise WorkflowError("Sampel tidak ditemukan.")
        if sample["status"] != SAMPLE_DIKIRIM:
            raise WorkflowError("Sampel ini sudah diproses.")
        request = _get_request(connection, sample["request_id"])
        settings = _settings(connection)
        failed = [item for item in SAMPLE_CRITERIA if not criteria.get(item)]
        age = now() - parse_ts(sample["collected_at"])
        if age > timedelta(hours=settings["sample_validity_hours"]):
            failed.append(f"Melewati masa berlaku sampel ({settings['sample_validity_hours']} jam)")
        result, request_sample_status, reason = SAMPLE_DITERIMA, SAMPLE_DITERIMA, notes.strip()
        if failed:
            result, request_sample_status = "Ditolak", SAMPLE_ULANG
            reason = "; ".join(failed) + (f" · {notes.strip()}" if notes.strip() else "")
        else:
            if tested_abo not in ABO_GROUPS or tested_rh not in RHESUS:
                raise WorkflowError("Hasil uji golongan ABO dan rhesus sampel wajib diisi.")
            problems = []
            if (tested_abo, tested_rh) != (request["abo"], request["rhesus"]):
                problems.append(f"hasil uji {tested_abo}{tested_rh} ≠ permintaan {request['abo']}{request['rhesus']}")
            if request["abo_history"] and (tested_abo, tested_rh) != (request["abo_history"], request["rh_history"]):
                problems.append(f"riwayat pasien {request['abo_history']}{request['rh_history']}")
            if problems:
                result, request_sample_status = "Discrepancy", SAMPLE_DISCREPANCY
                reason = "Discrepancy golongan: " + "; ".join(problems)
        connection.execute(
            """UPDATE samples SET status = ?, criteria = ?, tested_abo = ?, tested_rh = ?, reason = ?,
                   received_by = ?, received_at = ? WHERE id = ?""",
            (result, json.dumps(criteria, ensure_ascii=False), tested_abo or None, tested_rh or None,
             reason or None, actor["full_name"], ts(), sample["id"]),
        )
        updates = {"sample_status": request_sample_status}
        if result == "Discrepancy":
            updates["investigation"] = reason
        assignments = ", ".join(f"{key} = ?" for key in updates)
        connection.execute(f"UPDATE blood_requests SET {assignments} WHERE id = ?", (*updates.values(), request["id"]))
        if result == SAMPLE_DITERIMA and not request["abo_history"]:
            connection.execute(
                "UPDATE patients SET abo_history = ?, rh_history = ? WHERE mrn = ?",
                (tested_abo, tested_rh, request["mrn"]),
            )
        if result != SAMPLE_DITERIMA:
            _notify_ward(connection, request["service_unit"], "Sampel",
                         f"Sampel {request['id']} {'ditolak' if result == 'Ditolak' else 'ditahan (discrepancy)'}",
                         f"{reason} · verifikasi identitas lalu ambil sampel baru", page="sampel", ref=request["id"])
            if result == "Discrepancy":
                _notify(connection, "Sampel", f"Discrepancy golongan {request['id']}", reason,
                        (ROLE_KEPALA,), page="permintaan", ref=request["id"])
        _audit(connection, actor, f"Sampel {result.lower()}", "sample", sample["id"], reason)
        return result


# --------------------------------------------------------------------------
# Crossmatch, pelepasan darurat, distribusi
# --------------------------------------------------------------------------
def _candidate_rows(connection: sqlite3.Connection, request: sqlite3.Row) -> list[dict[str, Any]]:
    return _rows(connection.execute(
        """SELECT * FROM blood_units WHERE status = ? AND abo = ? AND rhesus = ? AND component = ?
           AND expiry_date >= ? AND recall_flag = 0 ORDER BY expiry_date, received_at""",
        (TERSEDIA, request["abo"], request["rhesus"], request["component"], str(today())),
    ))


def candidate_units(request_id: str) -> list[dict[str, Any]]:
    """Kantong yang cocok, urut kedaluwarsa terdekat (FEFO)."""
    with connect_db() as connection:
        return _candidate_rows(connection, _get_request(connection, request_id))


def _remaining(connection: sqlite3.Connection, request: sqlite3.Row) -> int:
    progress = _request_progress(connection, request["id"])
    return request["quantity"] - progress["allocated"] - progress["issued"] - progress["in_test"]


def record_crossmatch(actor: dict, request_id: str, unit_id: str, *, method: str = "Sesuai SOP BDRS",
                      result: str, notes: str = "") -> str:
    """FR-05: Tersedia → Dalam crossmatch → Siap keluar (kompatibel) atau kembali Tersedia."""
    _require(actor, "crossmatch.record")
    if result not in ("Kompatibel", "Inkompatibel", "Dalam proses"):
        raise WorkflowError("Hasil crossmatch wajib dipilih.")
    if not method.strip():
        raise WorkflowError("Metode wajib diisi.")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        if request["status"] not in (REQ_DISETUJUI, REQ_SIAP):
            raise WorkflowError("Crossmatch hanya untuk permintaan yang sudah disetujui.")
        if request["sample_status"] != SAMPLE_DITERIMA:
            raise WorkflowError("Sampel pasien belum diterima dan dinyatakan layak.")
        if _remaining(connection, request) <= 0:
            raise WorkflowError("Kebutuhan kantong untuk permintaan ini sudah terpenuhi.")
        unit = _get_unit(connection, unit_id)
        if unit["unit_id"] not in {row["unit_id"] for row in _candidate_rows(connection, request)}:
            raise WorkflowError("Kantong harus berstatus Tersedia, cocok golongan & komponen, dan belum kedaluwarsa.")
        xm_id = _next_id(connection, "crossmatch", "XM-")
        _set_status(connection, unit, CROSSMATCH, actor, "Dialokasikan untuk crossmatch",
                    f"{request['id']} · {request['patient_name']}", allocated_request_id=request["id"])
        connection.execute(
            """INSERT INTO crossmatches(id, request_id, unit_id, method, result, notes, tested_by, started_at)
               VALUES(?, ?, ?, ?, 'Dalam proses', ?, ?, ?)""",
            (xm_id, request["id"], unit["unit_id"], method.strip(), notes.strip(), actor["full_name"], ts()),
        )
        _audit(connection, actor, "Mulai crossmatch", "crossmatch", xm_id, f"{request['id']} · {unit['unit_id']}")
        if result != "Dalam proses":
            _finish_crossmatch(connection, actor, xm_id, result, notes)
        return xm_id


def finish_crossmatch(actor: dict, crossmatch_id: str, *, result: str, notes: str = "") -> None:
    _require(actor, "crossmatch.record")
    if result not in ("Kompatibel", "Inkompatibel"):
        raise WorkflowError("Hasil crossmatch wajib dipilih.")
    with connect_db() as connection:
        _finish_crossmatch(connection, actor, crossmatch_id, result, notes)


def _finish_crossmatch(connection: sqlite3.Connection, actor: dict, crossmatch_id: str, result: str,
                       notes: str) -> None:
    xm = connection.execute("SELECT * FROM crossmatches WHERE id = ?", (normalize_id(crossmatch_id),)).fetchone()
    if xm is None:
        raise WorkflowError("Data crossmatch tidak ditemukan.")
    if xm["result"] != "Dalam proses":
        raise WorkflowError("Hasil crossmatch ini sudah dicatat.")
    request = _get_request(connection, xm["request_id"])
    unit = _get_unit(connection, xm["unit_id"])
    connection.execute(
        "UPDATE crossmatches SET result = ?, notes = ?, tested_at = ?, tested_by = ? WHERE id = ?",
        (result, notes.strip() or xm["notes"], ts(), actor["full_name"], xm["id"]),
    )
    if xm["emergency"]:
        # Crossmatch paralel setelah pelepasan darurat (flowchart 4).
        _event(connection, unit["unit_id"], actor, f"Crossmatch paralel: {result.lower()}", notes=xm["id"])
        if result == "Inkompatibel":
            if unit["status"] == SIAP:
                _set_status(connection, unit, TERSEDIA, actor, "Lepas reservasi (crossmatch paralel inkompatibel)",
                            xm["id"], allocated_request_id=None)
            _notify_ward(connection, request["service_unit"], "Crossmatch",
                         f"SEGERA: crossmatch paralel {request['id']} inkompatibel",
                         f"Unit {unit['unit_id']} · evaluasi klinis segera dan ikuti instruksi dokter",
                         ref=request["id"])
            _notify(connection, "Crossmatch", f"Crossmatch paralel inkompatibel {request['id']}",
                    f"Unit {unit['unit_id']} sudah dilepas darurat", BDRS_ROLES, page="crossmatch",
                    ref=request["id"])
            connection.execute("UPDATE blood_requests SET investigation = ? WHERE id = ?",
                               (f"Crossmatch paralel inkompatibel pada {unit['unit_id']} ({xm['id']})", request["id"]))
    elif result == "Kompatibel":
        if is_expired(unit):
            raise WorkflowError("Kantong kedaluwarsa tidak boleh disiapkan.")
        _set_status(connection, unit, SIAP, actor, "Crossmatch: kompatibel",
                    f"{xm['id']} · disiapkan untuk {request['id']}")
    else:
        _set_status(connection, unit, TERSEDIA, actor, "Crossmatch: inkompatibel",
                    f"{xm['id']} · kembali ke stok", allocated_request_id=None)
        connection.execute(
            "UPDATE blood_requests SET investigation = ? WHERE id = ?",
            (f"Inkompatibel dengan {unit['unit_id']} ({xm['id']}) — pemeriksaan lanjutan sesuai SOP", request["id"]),
        )
        _notify_ward(connection, request["service_unit"], "Crossmatch", f"Crossmatch {request['id']} inkompatibel",
                     "BDRS melanjutkan pencarian unit / pemeriksaan lanjutan; perkiraan waktu akan dikabarkan",
                     ref=request["id"])
        _notify(connection, "Crossmatch", f"Crossmatch inkompatibel {request['id']}",
                f"Unit {unit['unit_id']} · perlu pemeriksaan lanjutan", (ROLE_KEPALA,), page="crossmatch",
                ref=request["id"])
    _audit(connection, actor, f"Crossmatch {result.lower()}", "crossmatch", xm["id"],
           f"{request['id']} · {unit['unit_id']}")
    _refresh_request(connection, request["id"], actor)


def emergency_release(actor: dict, request_id: str, unit_id: str, *, dpjp: str, reason: str,
                      authorization_confirmed: bool) -> str:
    """Flowchart 4: pelepasan darurat CITO dengan otorisasi DPJP; crossmatch paralel menyusul."""
    _require(actor, "emergency.release")
    if not dpjp.strip() or not reason.strip():
        raise WorkflowError("Nama dokter penanggung jawab (DPJP) dan alasan klinis wajib diisi.")
    if not authorization_confirmed:
        raise WorkflowError("Persetujuan dan dokumen tanggung jawab DPJP harus lengkap.")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        if request["priority"] != "CITO":
            raise WorkflowError("Pelepasan darurat hanya untuk permintaan CITO.")
        if request["status"] in REQ_CLOSED:
            raise WorkflowError("Permintaan sudah ditutup.")
        if request["status"] == REQ_MENUNGGU:
            connection.execute(
                "UPDATE blood_requests SET status = ?, decided_by = ?, decided_at = ? WHERE id = ?",
                (REQ_DISETUJUI, actor["full_name"], ts(), request["id"]),
            )
            _audit(connection, actor, "Setujui permintaan (darurat)", "request", request["id"])
            request = _get_request(connection, request["id"])
        if _remaining(connection, request) <= 0:
            raise WorkflowError("Kebutuhan kantong untuk permintaan ini sudah terpenuhi.")
        unit = _get_unit(connection, unit_id)
        if unit["unit_id"] not in {row["unit_id"] for row in _candidate_rows(connection, request)}:
            raise WorkflowError("Unit tidak memenuhi syarat pelepasan darurat (harus Tersedia, cocok, belum kedaluwarsa).")
        xm_id = _next_id(connection, "crossmatch", "XM-")
        _set_status(connection, unit, CROSSMATCH, actor, "Dialokasikan (pelepasan darurat)",
                    f"{request['id']} · {request['patient_name']}", allocated_request_id=request["id"])
        unit = _get_unit(connection, unit["unit_id"])
        _set_status(connection, unit, SIAP, actor, "Pelepasan darurat disetujui DPJP",
                    f"{xm_id} · DPJP {dpjp.strip()} · {reason.strip()} · crossmatch paralel menyusul")
        connection.execute(
            """INSERT INTO crossmatches(id, request_id, unit_id, method, result, notes, emergency, dpjp,
                   emergency_reason, tested_by, started_at)
               VALUES(?, ?, ?, 'Crossmatch paralel (menyusul)', 'Dalam proses', '', 1, ?, ?, ?, ?)""",
            (xm_id, request["id"], unit["unit_id"], dpjp.strip(), reason.strip(), actor["full_name"], ts()),
        )
        _audit(connection, actor, "Pelepasan darurat", "crossmatch", xm_id,
               f"{request['id']} · {unit['unit_id']} · DPJP {dpjp.strip()}")
        _refresh_request(connection, request["id"], actor)
        return xm_id


def issue_unit(actor: dict, unit_id: str, *, scanned_id: str, checklist: dict[str, bool],
               receiver_name: str, notes: str = "") -> str:
    """FR-06: ID hasil scan wajib sama, checklist lengkap, kantong belum kedaluwarsa."""
    _require(actor, "unit.issue")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if normalize_id(scanned_id) != unit["unit_id"]:
            raise WorkflowError("ID tidak cocok — periksa kembali kantong yang diambil.")
        if unit["status"] != SIAP:
            raise WorkflowError("Hanya kantong berstatus Siap keluar yang bisa dikeluarkan.")
        if is_expired(unit):
            raise WorkflowError("Kantong kedaluwarsa diblokir dari distribusi.")
        if unit["recall_flag"]:
            raise WorkflowError("Kantong terkena recall dan diblokir dari distribusi.")
        if any(not checklist.get(item) for item in ISSUE_CHECKLIST):
            raise WorkflowError("Semua verifikasi wajib dicentang.")
        if not receiver_name.strip():
            raise WorkflowError("Nama petugas ruangan penerima wajib diisi.")
        request = _get_request(connection, unit["allocated_request_id"])
        if request["status"] in (REQ_DIBATALKAN, REQ_DITOLAK):
            raise WorkflowError("Permintaan sudah dibatalkan / ditolak.")
        ds_id = _next_id(connection, "distribution", "DS-")
        connection.execute(
            """INSERT INTO distributions(id, request_id, unit_id, service_unit, received_by_name, issued_by,
                   verification, notes, issued_at, outcome) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ds_id, request["id"], unit["unit_id"], request["service_unit"], receiver_name.strip(),
             actor["full_name"], json.dumps({**checklist, "Belum kedaluwarsa (dicek sistem)": True},
                                            ensure_ascii=False), notes.strip(), ts(), DIKELUARKAN),
        )
        _set_status(connection, unit, DIKELUARKAN, actor, "Darah dikeluarkan",
                    f"{ds_id} · ke {request['service_unit']} · diterima {receiver_name.strip()}")
        _notify_ward(connection, request["service_unit"], "Distribusi", f"Darah dikeluarkan untuk {request['id']}",
                     f"{unit['unit_id']} · diterima {receiver_name.strip()} · lakukan verifikasi dua petugas sebelum transfusi",
                     page="transfusi", ref=unit["unit_id"])
        _audit(connection, actor, "Keluarkan darah", "distribution", ds_id, f"{unit['unit_id']} → {request['id']}")
        _refresh_request(connection, request["id"], actor)
        return ds_id


# --------------------------------------------------------------------------
# Ruangan: transfusi, pengembalian, reaksi
# --------------------------------------------------------------------------
def _ward_context(connection: sqlite3.Connection, actor: dict, unit_id: str) -> tuple[sqlite3.Row, sqlite3.Row]:
    unit = _get_unit(connection, unit_id)
    distribution = connection.execute(
        "SELECT * FROM distributions WHERE unit_id = ? ORDER BY issued_at DESC LIMIT 1", (unit["unit_id"],)
    ).fetchone()
    if distribution is None:
        raise WorkflowError("Kantong ini belum pernah dikeluarkan ke ruangan.")
    _require_scope(actor, distribution["service_unit"])
    return unit, distribution


def start_transfusion(actor: dict, unit_id: str, *, scanned_id: str, identity_ok: bool,
                      second_verifier: str, vitals_pre: dict[str, Any], notes: str = "") -> str:
    """Flowchart 1: verifikasi dua petugas di sisi pasien, tanda vital sebelum transfusi."""
    _require(actor, "transfusion.record")
    with connect_db() as connection:
        unit, distribution = _ward_context(connection, actor, unit_id)
        if normalize_id(scanned_id) != unit["unit_id"]:
            raise WorkflowError("ID kantong hasil scan tidak cocok dengan kantong yang dipilih.")
        if unit["status"] != DIKELUARKAN:
            raise WorkflowError("Transfusi hanya bisa dimulai untuk kantong berstatus Dikeluarkan.")
        if unit["recall_flag"]:
            raise WorkflowError("Kantong terkena recall — jangan ditransfusikan, kembalikan ke BDRS.")
        if is_expired(unit):
            raise WorkflowError("Kantong sudah kedaluwarsa — jangan ditransfusikan.")
        if connection.execute("SELECT 1 FROM transfusions WHERE unit_id = ? AND status = 'Berjalan'",
                              (unit["unit_id"],)).fetchone():
            raise WorkflowError("Transfusi kantong ini sudah berjalan.")
        if not second_verifier.strip() or second_verifier.strip().lower() == actor["full_name"].lower():
            raise WorkflowError("Isi nama petugas kedua yang ikut memverifikasi (berbeda dari Anda).")
        if not identity_ok:
            _event(connection, unit["unit_id"], actor, "Verifikasi sisi pasien: TIDAK COCOK",
                   notes="Transfusi ditahan; kantong diamankan dan BDRS dihubungi")
            _notify(connection, "Distribusi", f"Ketidakcocokan identitas di ruangan: {unit['unit_id']}",
                    f"{distribution['service_unit']} · transfusi ditahan, perlu klarifikasi BDRS", BDRS_ROLES,
                    page="tracking", ref=unit["unit_id"])
            _audit(connection, actor, "Verifikasi sisi pasien gagal", "unit", unit["unit_id"])
            return "mismatch"
        pre = _validate_vitals(vitals_pre, "sebelum transfusi")
        tx_id = _next_id(connection, "transfusion", "TX-")
        connection.execute(
            """INSERT INTO transfusions(id, unit_id, request_id, nurse, second_verifier, started_at, vitals_pre,
                   status, notes) VALUES(?, ?, ?, ?, ?, ?, ?, 'Berjalan', ?)""",
            (tx_id, unit["unit_id"], distribution["request_id"], actor["full_name"], second_verifier.strip(),
             ts(), pre, notes.strip()),
        )
        _event(connection, unit["unit_id"], actor, "Transfusi dimulai",
               notes=f"{tx_id} · diverifikasi bersama {second_verifier.strip()}")
        _audit(connection, actor, "Mulai transfusi", "transfusion", tx_id, unit["unit_id"])
        return tx_id


def finish_transfusion(actor: dict, unit_id: str, *, vitals_15: dict[str, Any], vitals_post: dict[str, Any],
                       notes: str = "") -> None:
    _require(actor, "transfusion.record")
    with connect_db() as connection:
        unit, distribution = _ward_context(connection, actor, unit_id)
        tx = connection.execute("SELECT * FROM transfusions WHERE unit_id = ? AND status = 'Berjalan'",
                                (unit["unit_id"],)).fetchone()
        if tx is None:
            raise WorkflowError("Belum ada transfusi berjalan untuk kantong ini.")
        v15 = _validate_vitals(vitals_15, "15 menit pertama")
        post = _validate_vitals(vitals_post, "sesudah transfusi")
        connection.execute(
            "UPDATE transfusions SET vitals_15 = ?, vitals_post = ?, finished_at = ?, status = 'Selesai', notes = ? WHERE id = ?",
            (v15, post, ts(), (tx["notes"] or "") + (f" {notes.strip()}" if notes.strip() else ""), tx["id"]),
        )
        connection.execute(
            "UPDATE distributions SET outcome = ?, outcome_at = ?, outcome_by = ? WHERE id = ?",
            (DITRANSFUSIKAN, ts(), actor["full_name"], distribution["id"]),
        )
        _set_status(connection, unit, DITRANSFUSIKAN, actor, "Transfusi selesai", f"{tx['id']} · tanpa reaksi")
        _audit(connection, actor, "Selesai transfusi", "transfusion", tx["id"], unit["unit_id"])


def return_unit(actor: dict, unit_id: str, *, reason: str, minutes_out: int, condition_ok: bool,
                notes: str = "") -> None:
    """Flowchart 7: kantong dikembalikan; waktu di luar penyimpanan dihitung."""
    _require(actor, "unit.return")
    if not reason.strip():
        raise WorkflowError("Alasan pengembalian wajib diisi.")
    if int(minutes_out) < 0:
        raise WorkflowError("Lama di luar penyimpanan tidak boleh negatif.")
    with connect_db() as connection:
        unit, distribution = _ward_context(connection, actor, unit_id)
        if unit["status"] != DIKELUARKAN:
            raise WorkflowError("Hanya kantong berstatus Dikeluarkan yang bisa dikembalikan.")
        if connection.execute("SELECT 1 FROM transfusions WHERE unit_id = ? AND status = 'Berjalan'",
                              (unit["unit_id"],)).fetchone():
            raise WorkflowError("Transfusi sudah dimulai — kantong tidak bisa dikembalikan ke stok.")
        limit = _settings(connection)["max_out_of_storage_minutes"]
        over = int(minutes_out) > limit or not condition_ok
        connection.execute(
            """UPDATE distributions SET outcome = ?, outcome_at = ?, outcome_by = ?, return_reason = ?,
                   minutes_out = ?, condition_ok = ? WHERE id = ?""",
            (DIKEMBALIKAN, ts(), actor["full_name"], reason.strip(), int(minutes_out), int(condition_ok),
             distribution["id"]),
        )
        flag = f" · MELEWATI batas {limit} menit / kondisi tidak baik" if over else ""
        _set_status(connection, unit, DIKEMBALIKAN, actor, "Dikembalikan dari ruangan",
                    f"{reason.strip()} · {int(minutes_out)} menit di luar penyimpanan{flag}")
        if unit["recall_flag"]:
            unit = _get_unit(connection, unit["unit_id"])
            _set_status(connection, unit, DIBLOKIR, actor, "Diblokir karena recall", "Kantong kembali dari ruangan")
        _notify(connection, "Pengembalian", f"Kantong dikembalikan: {unit['unit_id']}",
                f"Dari {distribution['service_unit']} · {reason.strip()}{flag} · perlu cek ulang", BDRS_ROLES,
                page="pemusnahan", ref=unit["unit_id"])
        _audit(connection, actor, "Pengembalian dari ruangan", "unit", unit["unit_id"], reason.strip())
        _refresh_request(connection, distribution["request_id"], actor)


def report_reaction(actor: dict, unit_id: str, *, symptoms: str, severity: str, actions_taken: str,
                    two_staff_check: bool) -> str:
    """Flowchart 8: hentikan transfusi, cek ulang dua petugas, laporkan ke BDRS."""
    _require(actor, "reaction.report")
    if not symptoms.strip() or severity not in REACTION_SEVERITY:
        raise WorkflowError("Gejala dan derajat reaksi wajib diisi.")
    if not two_staff_check:
        raise WorkflowError("Periksa ulang identitas pasien dan kantong oleh dua petugas terlebih dahulu.")
    with connect_db() as connection:
        unit, distribution = _ward_context(connection, actor, unit_id)
        if unit["status"] not in (DIKELUARKAN, DITRANSFUSIKAN):
            raise WorkflowError("Reaksi hanya bisa dilaporkan untuk kantong yang sedang/sudah ditransfusikan.")
        tx = connection.execute("SELECT * FROM transfusions WHERE unit_id = ? AND status = 'Berjalan'",
                                (unit["unit_id"],)).fetchone()
        if unit["status"] == DIKELUARKAN:
            if tx is None:
                raise WorkflowError("Transfusi kantong ini belum dimulai.")
            connection.execute("UPDATE transfusions SET status = 'Dihentikan (reaksi)', finished_at = ? WHERE id = ?",
                               (ts(), tx["id"]))
            connection.execute("UPDATE distributions SET outcome = ?, outcome_at = ?, outcome_by = ? WHERE id = ?",
                               (DITRANSFUSIKAN, ts(), actor["full_name"], distribution["id"]))
            _set_status(connection, unit, DITRANSFUSIKAN, actor, "Transfusi dihentikan: reaksi",
                        f"Derajat {severity.lower()} · kantong & sampel pasca-transfusi dikirim ke BDRS")
        rx_id = _next_id(connection, "reaction", "RX-")
        connection.execute(
            """INSERT INTO reactions(id, unit_id, request_id, service_unit, reported_by, reported_at, symptoms,
                   severity, actions, status) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'Dilaporkan')""",
            (rx_id, unit["unit_id"], distribution["request_id"], distribution["service_unit"], actor["full_name"],
             ts(), symptoms.strip(), severity, actions_taken.strip()),
        )
        _event(connection, unit["unit_id"], actor, "Reaksi transfusi dilaporkan", notes=f"{rx_id} · {severity}")
        title = f"{'REAKSI BERAT' if severity == 'Berat' else 'Reaksi transfusi'}: {unit['unit_id']}"
        _notify(connection, "Hemovigilans", title, f"{rx_id} · {distribution['service_unit']} · {symptoms.strip()}",
                BDRS_ROLES, page="hemovigilans", ref=rx_id)
        _notify(connection, "Hemovigilans", title, f"{rx_id} · nilai derajat klinis dan tata laksana",
                (ROLE_DOKTER,), distribution["service_unit"], page="hemovigilans", ref=rx_id)
        _audit(connection, actor, "Lapor reaksi transfusi", "reaction", rx_id, severity)
        return rx_id


def review_reaction(actor: dict, reaction_id: str, *, classification: str, imputability: str,
                    reported_to_utd: bool, conclusion: str) -> None:
    _require(actor, "reaction.review")
    if classification not in REACTION_CLASSES or imputability not in IMPUTABILITY or not conclusion.strip():
        raise WorkflowError("Klasifikasi, imputabilitas, dan kesimpulan investigasi wajib diisi.")
    with connect_db() as connection:
        rx = connection.execute("SELECT * FROM reactions WHERE id = ?", (normalize_id(reaction_id),)).fetchone()
        if rx is None:
            raise WorkflowError("Laporan reaksi tidak ditemukan.")
        if rx["status"] != "Dilaporkan":
            raise WorkflowError("Investigasi laporan ini sudah ditutup.")
        connection.execute(
            """UPDATE reactions SET status = 'Investigasi selesai', classification = ?, imputability = ?,
                   reported_to_utd = ?, conclusion = ?, reviewed_by = ?, reviewed_at = ? WHERE id = ?""",
            (classification, imputability, int(reported_to_utd), conclusion.strip(), actor["full_name"], ts(), rx["id"]),
        )
        unit = _get_unit(connection, rx["unit_id"])
        _event(connection, unit["unit_id"], actor, "Investigasi hemovigilans selesai",
               notes=f"{rx['id']} · {classification} · {imputability}")
        if reported_to_utd:
            _notify(connection, "Hemovigilans", f"Laporan reaksi transfusi dari RS: {unit['bag_number']}",
                    f"{classification} · {imputability} · evaluasi donor/komponen; terbitkan recall bila perlu",
                    (ROLE_PMI,), unit["supplier"], page="pmi_retur", ref=unit["bag_number"])
        _notify_ward(connection, rx["service_unit"], "Hemovigilans", f"Investigasi {rx['id']} selesai",
                     f"{classification} · {conclusion.strip()}", page="hemovigilans", ref=rx["id"])
        _audit(connection, actor, "Investigasi hemovigilans", "reaction", rx["id"], classification)


def cancel_request(actor: dict, request_id: str, *, reason: str, notes: str = "") -> None:
    """Flowchart 7: batal / pulang / meninggal → lepas reservasi; kantong di ruangan wajib dikembalikan."""
    _require(actor, "request.cancel")
    if reason not in CANCEL_REASONS:
        raise WorkflowError("Pilih alasan pembatalan.")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        _require_scope(actor, request["service_unit"])
        outstanding = connection.execute(
            "SELECT unit_id FROM blood_units WHERE allocated_request_id = ? AND status = ?",
            (request["id"], DIKELUARKAN),
        ).fetchall()
        # Selesai = semua kantong sudah diserahkan; masih boleh dibatalkan selama ada kantong
        # di ruangan yang belum ditransfusikan (kantong itu lalu wajib dikembalikan).
        if request["status"] in (REQ_DITOLAK, REQ_DIBATALKAN) or (request["status"] == REQ_SELESAI and not outstanding):
            raise WorkflowError("Permintaan sudah ditutup.")
        for xm in connection.execute(
            "SELECT * FROM crossmatches WHERE request_id = ? AND result = 'Dalam proses' AND emergency = 0",
            (request["id"],),
        ).fetchall():
            connection.execute("UPDATE crossmatches SET result = 'Dibatalkan', tested_at = ? WHERE id = ?",
                               (ts(), xm["id"]))
        for unit in connection.execute(
            "SELECT * FROM blood_units WHERE allocated_request_id = ? AND status IN (?, ?)",
            (request["id"], SIAP, CROSSMATCH),
        ).fetchall():
            _set_status(connection, unit, TERSEDIA, actor, "Lepas reservasi",
                        f"{request['id']} dibatalkan: {reason}", allocated_request_id=None)
        connection.execute(
            "UPDATE blood_requests SET status = ?, cancel_reason = ? WHERE id = ?",
            (REQ_DIBATALKAN, f"{reason}{' · ' + notes.strip() if notes.strip() else ''}", request["id"]),
        )
        if outstanding:
            _notify_ward(connection, request["service_unit"], "Pengembalian",
                         f"Kembalikan kantong {request['id']} ke BDRS",
                         f"{', '.join(row['unit_id'] for row in outstanding)} · amankan kantong dan catat waktu keluar",
                         page="transfusi", ref=request["id"])
        _notify(connection, "Permintaan", f"{request['id']} dibatalkan", f"{reason} · reservasi dilepas",
                BDRS_ROLES, page="permintaan", ref=request["id"])
        _audit(connection, actor, "Batalkan permintaan", "request", request["id"], reason)


def transfer_request(actor: dict, request_id: str, *, new_unit: str, notes: str = "") -> None:
    """Flowchart 7: pasien pindah ruangan — perbarui lokasi dan tim penanggung jawab."""
    _require(actor, "request.transfer")
    if new_unit not in SERVICE_UNITS:
        raise WorkflowError("Pilih unit tujuan.")
    with connect_db() as connection:
        request = _get_request(connection, request_id)
        _require_scope(actor, request["service_unit"])
        if request["status"] in REQ_CLOSED:
            raise WorkflowError("Permintaan sudah ditutup.")
        if new_unit == request["service_unit"]:
            raise WorkflowError("Unit tujuan sama dengan unit saat ini.")
        connection.execute("UPDATE blood_requests SET service_unit = ? WHERE id = ?", (new_unit, request["id"]))
        _notify_ward(connection, new_unit, "Permintaan", f"Pasien pindah: {request['id']}",
                     f"{request['patient_name']} pindah dari {request['service_unit']}", ref=request["id"])
        _notify(connection, "Permintaan", f"Pasien pindah ruangan: {request['id']}",
                f"{request['service_unit']} → {new_unit}", BDRS_ROLES, page="permintaan", ref=request["id"])
        _audit(connection, actor, "Pindah ruangan", "request", request["id"],
               f"{request['service_unit']} → {new_unit} {notes.strip()}")


# --------------------------------------------------------------------------
# Cek ulang, pemusnahan
# --------------------------------------------------------------------------
def recheck_unit(actor: dict, unit_id: str, *, checklist: dict[str, bool], location: str, notes: str = "") -> None:
    _require(actor, "unit.recheck")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if unit["status"] != DIKEMBALIKAN:
            raise WorkflowError("Cek ulang hanya untuk kantong berstatus Dikembalikan.")
        if unit["recall_flag"]:
            raise WorkflowError("Kantong terkena recall — tidak boleh kembali ke stok.")
        if is_expired(unit):
            raise WorkflowError("Kantong sudah kedaluwarsa — ajukan pemusnahan.")
        last = connection.execute(
            "SELECT * FROM distributions WHERE unit_id = ? ORDER BY issued_at DESC LIMIT 1", (unit["unit_id"],)
        ).fetchone()
        limit = _settings(connection)["max_out_of_storage_minutes"]
        if last and ((last["minutes_out"] or 0) > limit or last["condition_ok"] == 0):
            raise WorkflowError(
                f"Kantong melewati batas {limit} menit di luar penyimpanan atau kondisinya tidak baik — ajukan pemusnahan."
            )
        if any(not checklist.get(item) for item in RECHECK_CHECKLIST):
            raise WorkflowError("Kembali ke stok hanya jika semua syarat cek ulang terpenuhi.")
        if location not in LOCATIONS or location == QUARANTINE_LOCATION:
            raise WorkflowError("Pilih lokasi penyimpanan stok.")
        _set_status(connection, unit, TERSEDIA, actor, "Cek ulang: lolos",
                    f"Kembali ke stok · {location}{' · ' + notes.strip() if notes.strip() else ''}",
                    allocated_request_id=None, location=location)
        _audit(connection, actor, "Cek ulang lolos", "unit", unit["unit_id"])


def _disposal_eligible(unit: sqlite3.Row | dict) -> bool:
    if unit["status"] in (TIDAK_LAYAK, DIKEMBALIKAN, DIBLOKIR):
        return True
    return unit["status"] in (KARANTINA, TERSEDIA, SIAP, CROSSMATCH) and is_expired(unit)


def disposal_candidates() -> list[dict[str, Any]]:
    with connect_db() as connection:
        rows = _rows(connection.execute(
            """SELECT u.* FROM blood_units u WHERE u.status IN (?, ?, ?, ?, ?, ?, ?)
               AND NOT EXISTS (SELECT 1 FROM disposals d WHERE d.unit_id = u.unit_id AND d.status = 'Menunggu persetujuan')
               AND NOT EXISTS (SELECT 1 FROM returns_to_utd r WHERE r.unit_id = u.unit_id AND r.status = 'Menunggu persetujuan UTD')
               ORDER BY u.expiry_date""",
            (TIDAK_LAYAK, DIKEMBALIKAN, DIBLOKIR, KARANTINA, TERSEDIA, SIAP, CROSSMATCH),
        ))
    return [row for row in rows if _disposal_eligible(row)]


def propose_disposal(actor: dict, unit_id: str, *, reason: str, report_number: str, witness: str,
                     method: str) -> str:
    _require(actor, "disposal.propose")
    if not reason.strip() or not report_number.strip() or not witness.strip():
        raise WorkflowError("Alasan, nomor berita acara, dan saksi wajib diisi.")
    if method not in DISPOSAL_METHODS:
        raise WorkflowError("Pilih metode pemusnahan.")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if not _disposal_eligible(unit):
            raise WorkflowError("Pemusnahan hanya untuk kantong tidak layak, kedaluwarsa, dikembalikan, atau diblokir.")
        if connection.execute("SELECT 1 FROM disposals WHERE unit_id = ? AND status = 'Menunggu persetujuan'",
                              (unit["unit_id"],)).fetchone():
            raise WorkflowError("Pemusnahan kantong ini sudah diajukan.")
        dp_id = _next_id(connection, "disposal", "DP-")
        connection.execute(
            """INSERT INTO disposals(id, unit_id, reason, report_number, witness, method, status, requested_by,
                   requested_at) VALUES(?, ?, ?, ?, ?, ?, 'Menunggu persetujuan', ?, ?)""",
            (dp_id, unit["unit_id"], reason.strip(), report_number.strip(), witness.strip(), method,
             actor["full_name"], ts()),
        )
        _event(connection, unit["unit_id"], actor, "Pemusnahan diajukan", notes=f"{dp_id} · {reason.strip()}")
        _notify(connection, "Pemusnahan", f"Persetujuan pemusnahan {unit['unit_id']}",
                f"{dp_id} · {reason.strip()} · BA {report_number.strip()}", (ROLE_KEPALA,), page="pemusnahan", ref=dp_id)
        _audit(connection, actor, "Ajukan pemusnahan", "disposal", dp_id, unit["unit_id"])
        return dp_id


def decide_disposal(actor: dict, disposal_id: str, *, approve: bool, note: str = "") -> None:
    _require(actor, "disposal.approve")
    with connect_db() as connection:
        disposal = connection.execute("SELECT * FROM disposals WHERE id = ?", (normalize_id(disposal_id),)).fetchone()
        if disposal is None or disposal["status"] != "Menunggu persetujuan":
            raise WorkflowError("Pengajuan pemusnahan tidak ditemukan atau sudah diputuskan.")
        if not approve and not note.strip():
            raise WorkflowError("Alasan penolakan wajib diisi.")
        unit = _get_unit(connection, disposal["unit_id"])
        connection.execute(
            "UPDATE disposals SET status = ?, decided_by = ?, decided_at = ?, decision_note = ? WHERE id = ?",
            ("Disetujui" if approve else "Ditolak", actor["full_name"], ts(), note.strip(), disposal["id"]),
        )
        if approve:
            previous_request = unit["allocated_request_id"]
            _set_status(connection, unit, DIMUSNAHKAN, actor, "Dimusnahkan",
                        f"{disposal['id']} · BA {disposal['report_number']} · saksi {disposal['witness']} · {disposal['method']}",
                        allocated_request_id=None)
            if previous_request and unit["status"] in (SIAP, CROSSMATCH):
                _refresh_request(connection, previous_request, actor)
        else:
            _event(connection, unit["unit_id"], actor, "Pemusnahan ditolak", notes=f"{disposal['id']} · {note.strip()}")
        _audit(connection, actor, "Setujui pemusnahan" if approve else "Tolak pemusnahan", "disposal",
               disposal["id"], unit["unit_id"])


# --------------------------------------------------------------------------
# UTD PMI: permintaan stok, manifest, retur, recall
# --------------------------------------------------------------------------
def create_supply_request(actor: dict, *, supplier: str, abo: str, rhesus: str, component: str,
                          quantity: int, priority: str, notes: str = "") -> str:
    _require(actor, "supply.request")
    if supplier not in SUPPLIERS:
        raise WorkflowError("Pilih UTD tujuan.")
    if abo not in ABO_GROUPS or rhesus not in RHESUS or component not in COMPONENTS:
        raise WorkflowError("Golongan, rhesus, dan komponen wajib dipilih.")
    if not 1 <= int(quantity or 0) <= 100:
        raise WorkflowError("Jumlah harus 1–100 kantong.")
    if priority not in PRIORITIES:
        raise WorkflowError("Prioritas wajib dipilih.")
    with connect_db() as connection:
        sr_id = _next_id(connection, "supply", "SR-")
        connection.execute(
            """INSERT INTO supply_requests(id, supplier, abo, rhesus, component, quantity, priority, notes, status,
                   created_by, created_at) VALUES(?, ?, ?, ?, ?, ?, ?, ?, 'Menunggu UTD', ?, ?)""",
            (sr_id, supplier, abo, rhesus, component, int(quantity), priority, notes.strip(), actor["full_name"], ts()),
        )
        _notify(connection, "UTD", f"Permintaan stok baru {sr_id}{' (CITO)' if priority == 'CITO' else ''}",
                f"{abo}{rhesus} {component} × {quantity} dari BDRS RS", (ROLE_PMI,), supplier, page="pmi_permintaan",
                ref=sr_id)
        _audit(connection, actor, "Minta stok ke UTD", "supply", sr_id, f"{abo}{rhesus} {component} × {quantity}")
        return sr_id


def respond_supply_request(actor: dict, supply_request_id: str, *, accept: bool, note: str = "") -> None:
    _require(actor, "supply.respond")
    with connect_db() as connection:
        sr = connection.execute("SELECT * FROM supply_requests WHERE id = ?", (normalize_id(supply_request_id),)).fetchone()
        if sr is None:
            raise WorkflowError("Permintaan stok tidak ditemukan.")
        _require_supplier(actor, sr["supplier"])
        if sr["status"] != "Menunggu UTD":
            raise WorkflowError("Permintaan stok ini sudah ditanggapi.")
        if not accept and not note.strip():
            raise WorkflowError("Alasan penolakan wajib diisi.")
        status = "Diproses UTD" if accept else "Ditolak UTD"
        connection.execute(
            "UPDATE supply_requests SET status = ?, responded_by = ?, responded_at = ?, response_note = ? WHERE id = ?",
            (status, actor["full_name"], ts(), note.strip(), sr["id"]),
        )
        _notify(connection, "UTD", f"{sr['id']} {status.lower()}", note.strip() or "UTD menyiapkan pengiriman",
                BDRS_ROLES, page="pasokan", ref=sr["id"])
        _audit(connection, actor, f"Tanggapi permintaan stok: {status}", "supply", sr["id"], note.strip())


def create_manifest(actor: dict, *, items: Sequence[dict[str, Any]], courier: str, document_number: str,
                    supply_request_id: str | None = None, notes: str = "") -> str:
    """Manifest pengiriman UTD: daftar kantong yang dikirim ke BDRS."""
    _require(actor, "manifest.create")
    supplier = actor["service_unit"]
    if not courier.strip() or not document_number.strip():
        raise WorkflowError("Nama kurir dan nomor surat jalan wajib diisi.")
    if not items:
        raise WorkflowError("Isi minimal satu kantong pada manifest.")
    with connect_db() as connection:
        errors = _validate_bags(connection, [item["bag_number"] for item in items])
        for item in items:
            bag = normalize_id(item["bag_number"])
            if connection.execute(
                "SELECT 1 FROM manifest_items WHERE bag_number = ? AND status = 'Dikirim'", (bag,)
            ).fetchone():
                errors.append(f"Nomor kantong {bag} sudah ada di manifest lain yang belum diterima.")
            if item["abo"] not in ABO_GROUPS or item["rhesus"] not in RHESUS or item["component"] not in COMPONENTS:
                errors.append("Golongan, rhesus, dan komponen wajib dipilih.")
            if not 1 <= int(item.get("volume_ml") or 0) <= 1000:
                errors.append("Volume harus 1–1000 mL.")
            collection, expiry = _as_date(item["collection_date"]), _as_date(item["expiry_date"])
            if collection > today():
                errors.append("Tanggal pengambilan tidak boleh di masa depan.")
            if expiry <= collection or expiry < today():
                errors.append(f"Tanggal kedaluwarsa {bag} tidak valid / sudah lewat.")
        sr = None
        if supply_request_id:
            sr = connection.execute("SELECT * FROM supply_requests WHERE id = ?", (supply_request_id,)).fetchone()
            if sr is None or sr["supplier"] != supplier:
                errors.append("Permintaan stok tidak ditemukan untuk UTD ini.")
            elif sr["status"] not in ("Menunggu UTD", "Diproses UTD"):
                errors.append("Permintaan stok tersebut sudah dikirim / ditutup.")
        if errors:
            raise WorkflowError("\n".join(dict.fromkeys(errors)))
        mf_id = _next_id(connection, "manifest", "MF-")
        connection.execute(
            """INSERT INTO manifests(id, supplier, supply_request_id, courier, document_number, status, sent_by,
                   sent_at, notes) VALUES(?, ?, ?, ?, ?, 'Dalam pengiriman', ?, ?, ?)""",
            (mf_id, supplier, supply_request_id, courier.strip(), document_number.strip(), actor["full_name"], ts(),
             notes.strip()),
        )
        for item in items:
            connection.execute(
                """INSERT INTO manifest_items(manifest_id, bag_number, donor_code, abo, rhesus, component, volume_ml,
                       collection_date, expiry_date, status) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, 'Dikirim')""",
                (mf_id, normalize_id(item["bag_number"]), (item.get("donor_code") or "").strip() or None,
                 item["abo"], item["rhesus"], item["component"], int(item["volume_ml"]),
                 str(_as_date(item["collection_date"])), str(_as_date(item["expiry_date"]))),
            )
        if sr is not None:
            connection.execute("UPDATE supply_requests SET status = 'Dikirim' WHERE id = ?", (sr["id"],))
        _notify(connection, "UTD", f"Kiriman UTD dalam perjalanan: {mf_id}",
                f"{len(items)} kantong dari {supplier} · surat jalan {document_number.strip()}",
                (ROLE_PETUGAS, ROLE_KEPALA), page="penerimaan", ref=mf_id)
        _audit(connection, actor, "Kirim manifest", "manifest", mf_id, f"{len(items)} kantong")
        return mf_id


def receive_manifest(actor: dict, manifest_id: str, *, transport_temp: float | None, documents_ok: bool,
                     rejections: dict[int, str], location: str = QUARANTINE_LOCATION) -> dict[str, Any]:
    """Flowchart 2: inspeksi kiriman; yang lolos jadi unit Karantina, yang gagal diajukan retur."""
    _require(actor, "manifest.receive")
    with connect_db() as connection:
        manifest = connection.execute("SELECT * FROM manifests WHERE id = ?", (normalize_id(manifest_id),)).fetchone()
        if manifest is None or manifest["status"] != "Dalam pengiriman":
            raise WorkflowError("Manifest tidak ditemukan atau sudah diterima.")
        items = connection.execute("SELECT * FROM manifest_items WHERE manifest_id = ?", (manifest["id"],)).fetchall()
        accepted_items = [item for item in items if item["id"] not in rejections]
        if accepted_items and not documents_ok:
            raise WorkflowError("Dokumen pengiriman & hasil uji saring belum lengkap — tolak kiriman atau lengkapi dokumen.")
        if any(not str(reason).strip() for reason in rejections.values()):
            raise WorkflowError("Alasan penolakan setiap kantong wajib diisi.")
        accepted, rejected = [], []
        for item in items:
            if item["id"] in rejections:
                reason = str(rejections[item["id"]]).strip()
                rt_id = _next_id(connection, "retur", "RT-")
                connection.execute(
                    "UPDATE manifest_items SET status = 'Ditolak', reject_reason = ? WHERE id = ?", (reason, item["id"])
                )
                connection.execute(
                    """INSERT INTO returns_to_utd(id, supplier, unit_id, bag_number, reason, status, created_by, created_at)
                       VALUES(?, ?, NULL, ?, ?, 'Menunggu persetujuan UTD', ?, ?)""",
                    (rt_id, manifest["supplier"], item["bag_number"], f"Ditolak saat penerimaan: {reason}",
                     actor["full_name"], ts()),
                )
                rejected.append(item["bag_number"])
                continue
            if _as_date(item["expiry_date"]) < today():
                raise WorkflowError(f"Kantong {item['bag_number']} sudah kedaluwarsa — tolak kantong tersebut.")
            unit_id = _create_unit(connection, actor, {
                "bag_number": item["bag_number"], "supplier": manifest["supplier"], "donor_code": item["donor_code"],
                "abo": item["abo"], "rhesus": item["rhesus"], "component": item["component"],
                "volume_ml": item["volume_ml"], "collection_date": item["collection_date"],
                "received_at": ts(), "expiry_date": item["expiry_date"], "location": location,
                "temperature": transport_temp, "manifest_id": manifest["id"],
                "notes": f"Manifest {manifest['id']}",
            })
            connection.execute("UPDATE manifest_items SET status = 'Diterima', unit_id = ? WHERE id = ?",
                               (unit_id, item["id"]))
            accepted.append(unit_id)
        status = "Diterima" if not rejected else ("Ditolak" if not accepted else "Diterima sebagian")
        connection.execute(
            "UPDATE manifests SET status = ?, received_by = ?, received_at = ?, transport_temp = ? WHERE id = ?",
            (status, actor["full_name"], ts(), transport_temp, manifest["id"]),
        )
        if manifest["supply_request_id"]:
            connection.execute("UPDATE supply_requests SET status = 'Selesai' WHERE id = ?", (manifest["supply_request_id"],))
        if accepted:
            _notify(connection, "Pemeriksaan", f"{len(accepted)} kantong menunggu pemeriksaan",
                    f"Dari manifest {manifest['id']}", (ROLE_PETUGAS,), page="pemeriksaan")
        _notify(connection, "UTD", f"Kiriman {manifest['id']} {status.lower()} BDRS",
                f"{len(accepted)} diterima, {len(rejected)} ditolak" + (" · ada permintaan retur" if rejected else ""),
                (ROLE_PMI,), manifest["supplier"], page="pmi_manifest", ref=manifest["id"])
        _audit(connection, actor, "Terima manifest", "manifest", manifest["id"],
               f"{len(accepted)} diterima, {len(rejected)} ditolak, suhu {transport_temp}")
        return {"accepted": accepted, "rejected": rejected}


def create_return(actor: dict, unit_id: str, *, reason: str, report_number: str = "") -> str:
    _require(actor, "retur.create")
    if not reason.strip():
        raise WorkflowError("Alasan retur wajib diisi.")
    with connect_db() as connection:
        unit = _get_unit(connection, unit_id)
        if unit["status"] not in (TIDAK_LAYAK, DIBLOKIR, DIKEMBALIKAN):
            raise WorkflowError("Retur hanya untuk kantong Tidak layak, Diblokir (recall), atau Dikembalikan.")
        if connection.execute(
            "SELECT 1 FROM returns_to_utd WHERE unit_id = ? AND status = 'Menunggu persetujuan UTD'", (unit["unit_id"],)
        ).fetchone():
            raise WorkflowError("Retur kantong ini sudah diajukan.")
        rt_id = _next_id(connection, "retur", "RT-")
        connection.execute(
            """INSERT INTO returns_to_utd(id, supplier, unit_id, bag_number, reason, report_number, status, created_by,
                   created_at) VALUES(?, ?, ?, ?, ?, ?, 'Menunggu persetujuan UTD', ?, ?)""",
            (rt_id, unit["supplier"], unit["unit_id"], unit["bag_number"], reason.strip(), report_number.strip(),
             actor["full_name"], ts()),
        )
        _event(connection, unit["unit_id"], actor, "Retur ke UTD diajukan", notes=f"{rt_id} · {reason.strip()}")
        _notify(connection, "UTD", f"Permintaan retur {rt_id}", f"Kantong {unit['bag_number']} · {reason.strip()}",
                (ROLE_PMI,), unit["supplier"], page="pmi_retur", ref=rt_id)
        _audit(connection, actor, "Ajukan retur", "retur", rt_id, unit["unit_id"])
        return rt_id


def decide_return(actor: dict, return_id: str, *, approve: bool, note: str = "") -> None:
    _require(actor, "retur.confirm")
    with connect_db() as connection:
        rt = connection.execute("SELECT * FROM returns_to_utd WHERE id = ?", (normalize_id(return_id),)).fetchone()
        if rt is None or rt["status"] != "Menunggu persetujuan UTD":
            raise WorkflowError("Permintaan retur tidak ditemukan atau sudah diputuskan.")
        _require_supplier(actor, rt["supplier"])
        if not approve and not note.strip():
            raise WorkflowError("Alasan penolakan retur wajib diisi.")
        status = "Disetujui UTD" if approve else "Ditolak UTD"
        connection.execute(
            "UPDATE returns_to_utd SET status = ?, decided_by = ?, decided_at = ?, decision_note = ? WHERE id = ?",
            (status, actor["full_name"], ts(), note.strip(), rt["id"]),
        )
        if rt["unit_id"]:
            unit = _get_unit(connection, rt["unit_id"])
            if approve:
                _set_status(connection, unit, DIRETUR, actor, "Diretur ke UTD", f"{rt['id']} · {note.strip()}",
                            allocated_request_id=None)
            else:
                _event(connection, unit["unit_id"], actor, "Retur ditolak UTD",
                       notes=f"{rt['id']} · {note.strip()} · eskalasi ke penanggung jawab / pemusnahan")
        _notify(connection, "UTD", f"Retur {rt['id']} {status.lower()}",
                f"Kantong {rt['bag_number']}" + (f" · {note.strip()}" if note.strip() else "")
                + ("" if approve else " · tetap karantina, eskalasi / ajukan pemusnahan"),
                BDRS_ROLES, page="pasokan", ref=rt["id"])
        _audit(connection, actor, f"Retur {status.lower()}", "retur", rt["id"], rt["bag_number"])


def issue_recall(actor: dict, *, reason: str, donor_code: str = "", bag_numbers: Sequence[str] = ()) -> dict[str, Any]:
    """Flowchart 3 & 8: telusuri semua komponen dari donor yang sama, blokir, dan telusuri pasien."""
    _require(actor, "recall.issue")
    donor_code = donor_code.strip().upper()
    bags = [normalize_id(bag) for bag in bag_numbers if bag.strip()]
    if not reason.strip():
        raise WorkflowError("Alasan recall wajib diisi.")
    if not donor_code and not bags:
        raise WorkflowError("Isi kode donor atau nomor kantong yang di-recall.")
    supplier = actor["service_unit"]
    with connect_db() as connection:
        clauses, params = [], [supplier]
        if donor_code:
            clauses.append("UPPER(donor_code) = ?")
            params.append(donor_code)
        if bags:
            clauses.append(f"bag_number IN ({','.join('?' * len(bags))})")
            params.extend(bags)
        units = connection.execute(
            f"SELECT * FROM blood_units WHERE supplier = ? AND ({' OR '.join(clauses)})", params
        ).fetchall()
        rc_id = _next_id(connection, "recall", "RC-")
        affected = []
        for unit in units:
            before = unit["status"]
            connection.execute("UPDATE blood_units SET recall_flag = 1 WHERE unit_id = ?", (unit["unit_id"],))
            action = "Ditandai recall"
            if before in (KARANTINA, TERSEDIA, CROSSMATCH, SIAP, DIKEMBALIKAN):
                previous_request = unit["allocated_request_id"]
                connection.execute(
                    "UPDATE crossmatches SET result = 'Dibatalkan (recall)', tested_at = ? WHERE unit_id = ? AND result = 'Dalam proses'",
                    (ts(), unit["unit_id"]),
                )
                _set_status(connection, unit, DIBLOKIR, actor, "Diblokir karena recall", f"{rc_id} · {reason.strip()}",
                            allocated_request_id=None)
                action = "Diblokir dari distribusi"
                if previous_request and before in (SIAP, CROSSMATCH):
                    _refresh_request(connection, previous_request, actor)
                    _notify(connection, "Recall", f"Reservasi {previous_request} dilepas karena recall",
                            f"Unit {unit['unit_id']} diblokir · cari unit pengganti", BDRS_ROLES,
                            page="crossmatch", ref=previous_request)
            elif before == DIKELUARKAN:
                _event(connection, unit["unit_id"], actor, "Recall: tahan transfusi", notes=f"{rc_id} · {reason.strip()}")
                ds = connection.execute("SELECT * FROM distributions WHERE unit_id = ? ORDER BY issued_at DESC LIMIT 1",
                                        (unit["unit_id"],)).fetchone()
                if ds:
                    _notify(connection, "Recall", f"SEGERA: recall kantong {unit['unit_id']}",
                            "Jangan ditransfusikan / hentikan bila berjalan, kembalikan ke BDRS",
                            (ROLE_DOKTER, ROLE_PERAWAT, ROLE_UNIT), ds["service_unit"], page="transfusi",
                            ref=unit["unit_id"])
                action = "Ditahan di ruangan — wajib dikembalikan"
            elif before == DITRANSFUSIKAN:
                _event(connection, unit["unit_id"], actor, "Recall: telusur pasien (lookback)",
                       notes=f"{rc_id} · {reason.strip()}")
                ds = connection.execute(
                    """SELECT d.*, p.name AS patient_name, p.mrn FROM distributions d
                       JOIN blood_requests r ON r.id = d.request_id JOIN patients p ON p.id = r.patient_id
                       WHERE d.unit_id = ? ORDER BY d.issued_at DESC LIMIT 1""",
                    (unit["unit_id"],),
                ).fetchone()
                if ds:
                    _notify(connection, "Recall", f"Lookback pasien: {ds['patient_name']} ({ds['mrn']})",
                            f"Menerima {unit['unit_id']} yang di-recall · evaluasi klinis & hemovigilans",
                            (ROLE_KEPALA,), page="tracking", ref=unit["unit_id"])
                    _notify(connection, "Recall", f"Lookback pasien: {ds['patient_name']}",
                            f"Menerima {unit['unit_id']} yang di-recall · evaluasi klinis pasien terdampak",
                            (ROLE_DOKTER,), ds["service_unit"], page="tracking", ref=unit["unit_id"])
                action = "Sudah ditransfusikan — lookback pasien"
            else:
                _event(connection, unit["unit_id"], actor, "Recall dicatat", notes=f"{rc_id} · status akhir {before}")
                action = "Sudah keluar dari stok"
            affected.append({"unit_id": unit["unit_id"], "bag_number": unit["bag_number"], "status_before": before,
                             "action": action})
        connection.execute(
            """INSERT INTO recalls(id, supplier, donor_code, bag_numbers, reason, issued_by, issued_at, affected)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?)""",
            (rc_id, supplier, donor_code or None, ", ".join(bags) or None, reason.strip(), actor["full_name"], ts(),
             json.dumps(affected, ensure_ascii=False)),
        )
        _notify(connection, "Recall", f"Recall dari UTD: {rc_id}",
                f"{reason.strip()} · {len(affected)} unit terdampak di RS", (ROLE_PETUGAS, ROLE_KEPALA, ROLE_ADMIN),
                page="pasokan", ref=rc_id)
        _audit(connection, actor, "Terbitkan recall", "recall", rc_id, f"{len(affected)} unit · {reason.strip()}")
        return {"id": rc_id, "affected": affected}


# --------------------------------------------------------------------------
# Notifikasi
# --------------------------------------------------------------------------
NOTIFICATION_RULES = [
    ("Mendekati kedaluwarsa", "Sisa ≤ ambang hari (default 3)", "Petugas, kepala", "Otomatis — dicek setiap halaman dibuka"),
    ("Kantong kedaluwarsa", "Tanggal kedaluwarsa terlewati pada kantong aktif", "Petugas, kepala", "Otomatis"),
    ("Stok menipis / habis", "Stok tersedia per golongan ≤ ambang (default 3)", "Petugas, kepala", "Otomatis"),
    ("Tersimpan lama", "Umur simpan terpakai ≥ ambang % (default 75%)", "Petugas, kepala", "Otomatis"),
    ("Karantina terlalu lama", "Kantong belum diperiksa > ambang jam (default 24)", "Petugas", "Otomatis"),
    ("Permintaan baru", "Permintaan dibuat; CITO ditandai", "Petugas, kepala", "Otomatis (transaksi)"),
    ("Permintaan disetujui / ditolak", "Keputusan dicatat", "Dokter, perawat, unit peminta", "Otomatis (transaksi)"),
    ("Sampel ditolak / discrepancy", "Hasil penerimaan sampel", "Unit peminta, kepala", "Otomatis (transaksi)"),
    ("Crossmatch selesai / inkompatibel", "Hasil dicatat", "Bank darah, unit peminta", "Otomatis (transaksi)"),
    ("Darah dikeluarkan / dikembalikan", "Transaksi distribusi", "Bank darah dan unit tujuan", "Otomatis (transaksi)"),
    ("Reaksi transfusi", "Laporan dari ruangan", "Bank darah, kepala, dokter unit", "Otomatis (transaksi)"),
    ("Kiriman / retur / recall UTD", "Transaksi dengan UTD PMI", "Bank darah, UTD", "Otomatis (transaksi)"),
    ("Suhu penyimpanan", "Catatan suhu di luar batas", "Petugas, kepala", "Otomatis saat dicatat manual (sensor: pengembangan lanjutan)"),
]


def refresh_rule_notifications() -> None:
    """Pengecekan aturan: tidak duplikat untuk hal yang sama per hari."""
    with connect_db() as connection:
        settings = _settings(connection)
        day = str(today())
        counts = {group: 0 for group in BLOOD_GROUPS}
        for row in connection.execute(
            """SELECT abo || rhesus AS grp, COUNT(*) AS n FROM blood_units WHERE status = ? AND expiry_date >= ?
               AND recall_flag = 0 GROUP BY grp""", (TERSEDIA, day)
        ):
            counts[row["grp"]] = row["n"]
        for group, count in counts.items():
            if count <= settings["low_stock_threshold"]:
                state = "habis" if count == 0 else "menipis"
                _notify(connection, "Stok", f"Stok {group} {state}",
                        f"Tersedia {count} kantong (ambang {settings['low_stock_threshold']}) · koordinasikan dengan UTD",
                        BDRS_ROLES, page="inventori", ref=group, dedup=f"stock:{group}:{day}")
        active = connection.execute(
            f"SELECT * FROM blood_units WHERE status IN ({','.join('?' * len(IN_STORAGE_STATUSES))})",
            IN_STORAGE_STATUSES,
        ).fetchall()
        for unit in active:
            left = days_left(unit["expiry_date"])
            label = f"{unit['unit_id']} · {unit['abo']}{unit['rhesus']} {unit['component']} · {unit['location']}"
            if left < 0:
                _notify(connection, "Kedaluwarsa", "Kantong kedaluwarsa",
                        f"{label} · tidak boleh dikeluarkan, ajukan pemusnahan", BDRS_ROLES, page="pemusnahan",
                        ref=unit["unit_id"], dedup=f"expired:{unit['unit_id']}")
            elif left <= settings["near_expiry_days"]:
                title = "Kedaluwarsa hari ini" if left == 0 else f"Kedaluwarsa dalam {left} hari"
                _notify(connection, "Kedaluwarsa", title, label, BDRS_ROLES, page="inventori", ref=unit["unit_id"],
                        dedup=f"near:{unit['unit_id']}:{day}")
            if left >= 0 and shelf_life_used_pct(unit) >= settings["shelf_life_warning_pct"] and unit["status"] == TERSEDIA:
                _notify(connection, "Kedaluwarsa", "Tersimpan lama — prioritaskan (FEFO)",
                        f"{label} · {shelf_life_used_pct(unit)}% umur simpan terpakai", BDRS_ROLES, page="inventori",
                        ref=unit["unit_id"], dedup=f"long:{unit['unit_id']}")
            if unit["status"] == KARANTINA:
                hours = (now() - parse_ts(unit["received_at"])).total_seconds() / 3600
                if hours > settings["quarantine_alert_hours"]:
                    _notify(connection, "Pemeriksaan", f"Karantina > {settings['quarantine_alert_hours']} jam",
                            f"{label} belum diperiksa", (ROLE_PETUGAS,), page="pemeriksaan", ref=unit["unit_id"],
                            dedup=f"quarantine:{unit['unit_id']}")


def _visible_clause(user: dict) -> tuple[str, list[Any]]:
    clause = "(',' || n.roles || ',') LIKE ?"
    params: list[Any] = [f"%,{user['role']},%"]
    if user["role"] in WARD_ROLES or user["role"] == ROLE_PMI:
        clause += " AND (n.service_unit IS NULL OR n.service_unit = ?)"
        params.append(user["service_unit"])
    return clause, params


def notifications_for(user: dict, *, kind: str | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    clause, params = _visible_clause(user)
    sql = f"""SELECT n.*, r.read_at FROM notifications n
              LEFT JOIN notification_reads r ON r.notification_id = n.id AND r.user_id = ?
              WHERE {clause}"""
    params = [user["id"], *params]
    if kind:
        sql += " AND n.kind = ?"
        params.append(kind)
    sql += " ORDER BY n.id DESC"
    if limit:
        sql += f" LIMIT {int(limit)}"
    return fetch_all(sql, params)


def unread_count(user: dict) -> int:
    clause, params = _visible_clause(user)
    row = fetch_one(
        f"""SELECT COUNT(*) AS n FROM notifications n WHERE {clause}
            AND NOT EXISTS (SELECT 1 FROM notification_reads r WHERE r.notification_id = n.id AND r.user_id = ?)""",
        [*params, user["id"]],
    )
    return row["n"] if row else 0


def mark_read(user: dict, notification_ids: Sequence[int] | None = None) -> None:
    with connect_db() as connection:
        if notification_ids is None:
            clause, params = _visible_clause(user)
            notification_ids = [row[0] for row in connection.execute(
                f"SELECT n.id FROM notifications n WHERE {clause}", params)]
        connection.executemany(
            "INSERT OR IGNORE INTO notification_reads(notification_id, user_id, read_at) VALUES(?, ?, ?)",
            [(notification_id, user["id"], ts()) for notification_id in notification_ids],
        )


# --------------------------------------------------------------------------
# Dashboard
# --------------------------------------------------------------------------
def stock_by_group() -> dict[str, int]:
    counts = {group: 0 for group in BLOOD_GROUPS}
    for row in fetch_all(
        """SELECT abo || rhesus AS grp, COUNT(*) AS n FROM blood_units WHERE status = ? AND expiry_date >= ?
           AND recall_flag = 0 GROUP BY grp""", (TERSEDIA, str(today()))
    ):
        counts[row["grp"]] = row["n"]
    return counts


def stock_matrix() -> list[dict[str, Any]]:
    data = {group: {code: 0 for code in COMPONENTS} for group in BLOOD_GROUPS}
    for row in fetch_all(
        """SELECT abo || rhesus AS grp, component, COUNT(*) AS n FROM blood_units WHERE status = ?
           AND expiry_date >= ? AND recall_flag = 0 GROUP BY grp, component""", (TERSEDIA, str(today()))
    ):
        data[row["grp"]][row["component"]] = row["n"]
    return [{"Golongan": group, **values, "Total": sum(values.values())} for group, values in data.items()]


def stock_level(count: int, threshold: int) -> str:
    if count == 0:
        return "Habis"
    return "Menipis" if count <= threshold else "Aman"


def dashboard_kpis() -> dict[str, int]:
    day = str(today())
    settings = get_settings()
    with connect_db() as connection:
        def one(sql: str, params: Sequence[Any] = ()) -> int:
            return connection.execute(sql, params).fetchone()[0]

        near_limit = str(today() + timedelta(days=settings["near_expiry_days"]))
        return {
            "stok_tersedia": one("SELECT COUNT(*) FROM blood_units WHERE status = ? AND expiry_date >= ? AND recall_flag = 0",
                                 (TERSEDIA, day)),
            "masuk_hari_ini": one("SELECT COUNT(*) FROM blood_units WHERE substr(received_at, 1, 10) = ?", (day,)),
            "keluar_hari_ini": one("SELECT COUNT(*) FROM distributions WHERE substr(issued_at, 1, 10) = ?", (day,)),
            "permintaan_menunggu": one("SELECT COUNT(*) FROM blood_requests WHERE status = ?", (REQ_MENUNGGU,)),
            "permintaan_diproses": one("SELECT COUNT(*) FROM blood_requests WHERE status IN (?, ?)",
                                       (REQ_DISETUJUI, REQ_SIAP)),
            "disetujui_hari_ini": one("SELECT COUNT(*) FROM blood_requests WHERE substr(decided_at, 1, 10) = ? AND status != ?",
                                      (day, REQ_DITOLAK)),
            "mendekati_kedaluwarsa": one(
                f"""SELECT COUNT(*) FROM blood_units WHERE status IN ({','.join('?' * len(IN_STORAGE_STATUSES))})
                    AND expiry_date >= ? AND expiry_date <= ?""", (*IN_STORAGE_STATUSES, day, near_limit)),
            "kedaluwarsa_aktif": one(
                f"""SELECT COUNT(*) FROM blood_units WHERE status IN ({','.join('?' * len(IN_STORAGE_STATUSES))})
                    AND expiry_date < ?""", (*IN_STORAGE_STATUSES, day)),
            "menunggu_pemeriksaan": one("SELECT COUNT(*) FROM blood_units WHERE status = ?", (KARANTINA,)),
        }


def inout_last_days(days: int = 7) -> list[dict[str, Any]]:
    start = today() - timedelta(days=days - 1)
    received = {row["d"]: row["n"] for row in fetch_all(
        "SELECT substr(received_at, 1, 10) AS d, COUNT(*) AS n FROM blood_units WHERE received_at >= ? GROUP BY d",
        (str(start),))}
    issued = {row["d"]: row["n"] for row in fetch_all(
        "SELECT substr(issued_at, 1, 10) AS d, COUNT(*) AS n FROM distributions WHERE issued_at >= ? GROUP BY d",
        (str(start),))}
    result = []
    for offset in range(days):
        day = str(start + timedelta(days=offset))
        result.append({"Tanggal": day, "Masuk": received.get(day, 0), "Keluar": issued.get(day, 0)})
    return result


def status_composition() -> dict[str, int]:
    rows = fetch_all("SELECT status, COUNT(*) AS n FROM blood_units GROUP BY status")
    counts = {row["status"]: row["n"] for row in rows}
    return {status: counts.get(status, 0) for status in UNIT_STATUSES if counts.get(status)}


def expiring_units(limit: int = 8) -> list[dict[str, Any]]:
    settings = get_settings()
    rows = fetch_all(
        f"""SELECT * FROM blood_units WHERE status IN ({','.join('?' * len(IN_STORAGE_STATUSES))})
            AND expiry_date <= ? ORDER BY expiry_date, received_at LIMIT ?""",
        (*IN_STORAGE_STATUSES, str(today() + timedelta(days=settings["near_expiry_days"])), limit),
    )
    return rows


def long_storage_units(limit: int = 8) -> list[dict[str, Any]]:
    settings = get_settings()
    rows = fetch_all("SELECT * FROM blood_units WHERE status = ? AND expiry_date >= ?", (TERSEDIA, str(today())))
    for row in rows:
        row["used_pct"] = shelf_life_used_pct(row)
        row["stored_days"] = (today() - _as_date(row["received_at"])).days
    rows = [row for row in rows if row["used_pct"] >= settings["shelf_life_warning_pct"]]
    rows.sort(key=lambda row: -row["used_pct"])
    return rows[:limit]


def recent_activity(limit: int = 8) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM unit_events ORDER BY id DESC LIMIT ?", (limit,))


def menu_badges() -> dict[str, int]:
    return {
        "pemeriksaan": fetch_one("SELECT COUNT(*) AS n FROM blood_units WHERE status = ?", (KARANTINA,))["n"],
        "permintaan": fetch_one("SELECT COUNT(*) AS n FROM blood_requests WHERE status = ?", (REQ_MENUNGGU,))["n"],
        "sampel": fetch_one("SELECT COUNT(*) AS n FROM samples WHERE status = ?", (SAMPLE_DIKIRIM,))["n"],
        "crossmatch": fetch_one(
            "SELECT COUNT(*) AS n FROM blood_requests WHERE status = ? AND sample_status = ?",
            (REQ_DISETUJUI, SAMPLE_DITERIMA))["n"],
        "distribusi": fetch_one("SELECT COUNT(*) AS n FROM blood_units WHERE status = ?", (SIAP,))["n"],
        "pemusnahan": fetch_one("SELECT COUNT(*) AS n FROM disposals WHERE status = 'Menunggu persetujuan'")["n"],
    }


# --------------------------------------------------------------------------
# Pencarian & pelacakan
# --------------------------------------------------------------------------
def find_unit(query: str) -> dict[str, Any] | None:
    value = normalize_id(query)
    if not value:
        return None
    return fetch_one("SELECT * FROM blood_units WHERE unit_id = ? OR bag_number = ?", (value, value))


def unit_events(unit_id: str) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM unit_events WHERE unit_id = ? ORDER BY id", (normalize_id(unit_id),))


def unit_stages(unit: dict[str, Any]) -> list[tuple[str, bool]]:
    actions = {row["action"] for row in unit_events(unit["unit_id"])}
    statuses = {row["to_status"] for row in unit_events(unit["unit_id"])}
    final = unit["status"] in FINAL_STATUSES
    return [
        ("Diterima", True),
        ("Diperiksa", any(action.startswith("Pemeriksaan") for action in actions)),
        ("Disimpan", TERSEDIA in statuses),
        ("Crossmatch", CROSSMATCH in statuses),
        ("Dikeluarkan", DIKELUARKAN in statuses),
        ("Status akhir", final),
    ]


def trace_donor(donor_code: str) -> list[dict[str, Any]]:
    """Telusur donor → semua unit → pasien penerima."""
    return fetch_all(
        """SELECT u.unit_id, u.bag_number, u.donor_code, u.abo || u.rhesus AS golongan, u.component, u.status,
                  d.service_unit, p.name AS pasien, p.mrn, d.issued_at
           FROM blood_units u
           LEFT JOIN distributions d ON d.unit_id = u.unit_id AND d.outcome != 'Dikembalikan'
           LEFT JOIN blood_requests r ON r.id = d.request_id
           LEFT JOIN patients p ON p.id = r.patient_id
           WHERE UPPER(u.donor_code) = ? ORDER BY u.received_at""",
        (donor_code.strip().upper(),),
    )


def trace_patient(mrn: str) -> list[dict[str, Any]]:
    """Telusur pasien → unit yang diterima → donor/UTD sumber."""
    return fetch_all(
        """SELECT p.name AS pasien, p.mrn, r.id AS permintaan, u.unit_id, u.bag_number, u.donor_code, u.supplier,
                  u.abo || u.rhesus AS golongan, u.component, u.status, d.issued_at
           FROM patients p JOIN blood_requests r ON r.patient_id = p.id
           JOIN distributions d ON d.request_id = r.id JOIN blood_units u ON u.unit_id = d.unit_id
           WHERE p.mrn = ? ORDER BY d.issued_at""",
        (normalize_id(mrn),),
    )


# --------------------------------------------------------------------------
# QR Code
# --------------------------------------------------------------------------
def qr_svg_data_uri(payload: str, scale: int = 4) -> str:
    """QR hanya berisi ID unit (tanpa data pasien)."""
    try:
        import segno
    except ImportError:  # pragma: no cover - paket opsional
        return ""
    return segno.make(payload, error="m", micro=False).svg_data_uri(scale=scale, border=1, dark="#14171C")


def decode_qr_image(image_bytes: bytes) -> list[str]:
    """Membaca QR dari foto/kamera. Mengembalikan daftar teks yang terbaca."""
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:  # pragma: no cover - paket opsional
        raise WorkflowError("Pembaca QR dari gambar belum terpasang (pip install zxing-cpp). Ketik ID secara manual.")
    try:
        image = Image.open(io.BytesIO(image_bytes))
        return [result.text for result in zxingcpp.read_barcodes(image) if result.text]
    except Exception as exc:  # gambar rusak / format tidak dikenal
        raise WorkflowError(f"Gambar tidak bisa dibaca: {exc}") from exc


# --------------------------------------------------------------------------
# Laporan
# --------------------------------------------------------------------------
REPORT_TYPES = [
    "Laporan stok darah",
    "Laporan penerimaan",
    "Laporan pengeluaran & distribusi",
    "Laporan permintaan",
    "Laporan kedaluwarsa & pemusnahan",
    "Laporan pasokan UTD (permintaan stok, manifest, retur, recall)",
    "Laporan hemovigilans",
    "Laporan riwayat tracking",
]


def build_report(kind: str, start: date, end: date) -> list[dict[str, Any]]:
    start, end = _as_date(start), _as_date(end)
    if start > end:
        raise WorkflowError("Tanggal awal harus ≤ tanggal akhir.")
    lo, hi = f"{start} 00:00:00", f"{end} 23:59:59"
    if kind == REPORT_TYPES[0]:
        settings = get_settings()
        near = str(today() + timedelta(days=settings["near_expiry_days"]))
        rows = stock_matrix()
        near_counts = {row["grp"]: row["n"] for row in fetch_all(
            """SELECT abo || rhesus AS grp, COUNT(*) AS n FROM blood_units WHERE status = ? AND expiry_date >= ?
               AND expiry_date <= ? GROUP BY grp""", (TERSEDIA, str(today()), near))}
        for row in rows:
            row["Mendekati kedaluwarsa"] = near_counts.get(row["Golongan"], 0)
        return rows
    if kind == REPORT_TYPES[1]:
        return fetch_all(
            """SELECT received_at AS "Waktu terima", unit_id AS "ID unit", bag_number AS "No. kantong",
                      supplier AS "Sumber", abo || rhesus AS "Gol.", component AS "Komponen", volume_ml AS "Volume (mL)",
                      expiry_date AS "Kedaluwarsa", status AS "Status saat ini", received_by AS "Penerima",
                      COALESCE(manifest_id, '-') AS "Manifest"
               FROM blood_units WHERE received_at BETWEEN ? AND ? ORDER BY received_at""", (lo, hi))
    if kind == REPORT_TYPES[2]:
        return fetch_all(
            """SELECT d.id AS "No.", d.issued_at AS "Waktu keluar", d.unit_id AS "Unit",
                      u.abo || u.rhesus AS "Gol.", u.component AS "Komponen", d.request_id AS "Permintaan",
                      d.service_unit AS "Tujuan", d.received_by_name AS "Diterima oleh", d.issued_by AS "Petugas",
                      d.outcome AS "Status akhir", COALESCE(d.return_reason, '') AS "Alasan kembali"
               FROM distributions d JOIN blood_units u ON u.unit_id = d.unit_id
               WHERE d.issued_at BETWEEN ? AND ? ORDER BY d.issued_at""", (lo, hi))
    if kind == REPORT_TYPES[3]:
        return fetch_all(
            """SELECT r.id AS "ID", r.created_at AS "Diajukan", p.name AS "Pasien", p.mrn AS "No. RM",
                      r.service_unit AS "Unit", r.requesting_doctor AS "Dokter", r.abo || r.rhesus AS "Gol.",
                      r.component AS "Komponen", r.quantity AS "Jumlah", r.priority AS "Prioritas",
                      r.status AS "Status", COALESCE(r.decided_by, '') AS "Diputuskan oleh",
                      COALESCE(r.reject_reason, r.cancel_reason, '') AS "Alasan tolak/batal"
               FROM blood_requests r JOIN patients p ON p.id = r.patient_id
               WHERE r.created_at BETWEEN ? AND ? ORDER BY r.created_at""", (lo, hi))
    if kind == REPORT_TYPES[4]:
        disposed = fetch_all(
            """SELECT d.id AS "No.", d.requested_at AS "Diajukan", d.unit_id AS "Unit",
                      u.abo || u.rhesus AS "Gol.", u.component AS "Komponen", u.expiry_date AS "Kedaluwarsa",
                      d.reason AS "Alasan", d.report_number AS "No. BA", d.witness AS "Saksi", d.method AS "Metode",
                      d.status AS "Status", COALESCE(d.decided_by, '') AS "Disetujui oleh"
               FROM disposals d JOIN blood_units u ON u.unit_id = d.unit_id
               WHERE d.requested_at BETWEEN ? AND ? ORDER BY d.requested_at""", (lo, hi))
        expired = fetch_all(
            f"""SELECT '-' AS "No.", '-' AS "Diajukan", unit_id AS "Unit", abo || rhesus AS "Gol.",
                       component AS "Komponen", expiry_date AS "Kedaluwarsa", 'Kedaluwarsa, belum diajukan' AS "Alasan",
                       '' AS "No. BA", '' AS "Saksi", '' AS "Metode", status AS "Status", '' AS "Disetujui oleh"
                FROM blood_units u WHERE status IN ({','.join('?' * len(IN_STORAGE_STATUSES))})
                AND expiry_date BETWEEN ? AND ? AND expiry_date < ?
                AND NOT EXISTS (SELECT 1 FROM disposals d WHERE d.unit_id = u.unit_id)""",
            (*IN_STORAGE_STATUSES, str(start), str(end), str(today())))
        return disposed + expired
    if kind == REPORT_TYPES[5]:
        rows = fetch_all(
            """SELECT 'Permintaan stok' AS "Jenis", id AS "No.", created_at AS "Waktu", supplier AS "UTD",
                      abo || rhesus || ' ' || component || ' × ' || quantity AS "Rincian", status AS "Status"
               FROM supply_requests WHERE created_at BETWEEN ? AND ?
               UNION ALL
               SELECT 'Manifest', m.id, m.sent_at, m.supplier,
                      (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id) || ' kantong · ' ||
                      COALESCE(m.document_number, ''), m.status
               FROM manifests m WHERE m.sent_at BETWEEN ? AND ?
               UNION ALL
               SELECT 'Retur', id, created_at, supplier, bag_number || ' · ' || reason, status
               FROM returns_to_utd WHERE created_at BETWEEN ? AND ?
               UNION ALL
               SELECT 'Recall', id, issued_at, supplier, COALESCE(donor_code, bag_numbers) || ' · ' || reason, 'Diterbitkan'
               FROM recalls WHERE issued_at BETWEEN ? AND ?
               ORDER BY 3""", (lo, hi) * 4)
        return rows
    if kind == REPORT_TYPES[6]:
        return fetch_all(
            """SELECT id AS "No.", reported_at AS "Waktu", unit_id AS "Unit", service_unit AS "Unit layanan",
                      severity AS "Derajat", symptoms AS "Gejala", status AS "Status",
                      COALESCE(classification, '') AS "Klasifikasi", COALESCE(imputability, '') AS "Imputabilitas",
                      CASE reported_to_utd WHEN 1 THEN 'Ya' ELSE 'Tidak' END AS "Dilaporkan ke UTD"
               FROM reactions WHERE reported_at BETWEEN ? AND ? ORDER BY reported_at""", (lo, hi))
    if kind == REPORT_TYPES[7]:
        return fetch_all(
            """SELECT at AS "Waktu", unit_id AS "Unit", action AS "Aktivitas", COALESCE(from_status, '') AS "Status lama",
                      COALESCE(to_status, '') AS "Status baru", actor AS "Petugas", role AS "Role",
                      COALESCE(notes, '') AS "Keterangan"
               FROM unit_events WHERE at BETWEEN ? AND ? ORDER BY id""", (lo, hi))
    raise WorkflowError("Jenis laporan tidak dikenal.")


def report_summary(start: date, end: date) -> dict[str, int]:
    lo, hi = f"{_as_date(start)} 00:00:00", f"{_as_date(end)} 23:59:59"
    return {
        "masuk": fetch_one("SELECT COUNT(*) AS n FROM blood_units WHERE received_at BETWEEN ? AND ?", (lo, hi))["n"],
        "keluar": fetch_one("SELECT COUNT(*) AS n FROM distributions WHERE issued_at BETWEEN ? AND ?", (lo, hi))["n"],
        "permintaan": fetch_one("SELECT COUNT(*) AS n FROM blood_requests WHERE created_at BETWEEN ? AND ?", (lo, hi))["n"],
        "dimusnahkan": fetch_one(
            "SELECT COUNT(*) AS n FROM disposals WHERE status = 'Disetujui' AND decided_at BETWEEN ? AND ?", (lo, hi))["n"],
    }


def to_csv(rows: Sequence[dict[str, Any]]) -> bytes:
    buffer = io.StringIO()
    if rows:
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    return buffer.getvalue().encode("utf-8-sig")  # BOM agar terbaca rapi di Excel


# --------------------------------------------------------------------------
# Data contoh (dummy) — dibuat lewat fungsi alur kerja asli dengan jam dibekukan,
# sehingga riwayat setiap kantong konsisten.
# --------------------------------------------------------------------------
def _create_demo_users() -> dict[str, dict[str, Any]]:
    with connect_db() as connection:
        for username, full_name, role, unit in DEMO_ACCOUNTS:
            connection.execute(
                """INSERT OR IGNORE INTO users(username, full_name, role, service_unit, password_hash,
                       must_change_password, is_active, created_at) VALUES(?, ?, ?, ?, ?, 0, 1, ?)""",
                (username, full_name, role, unit, _hash_password(DEMO_PASSWORD), ts()),
            )
        return {row["username"]: public_user(row) for row in connection.execute("SELECT * FROM users")}


SHELF_LIFE_DAYS = {"WB": 35, "PRC": 35, "TC": 5, "FFP": 365, "Cryo": 365}
VOLUME = {"WB": 350, "PRC": 250, "TC": 50, "FFP": 200, "Cryo": 30}


def _seed_demo() -> None:
    rnd = random.Random(2026)
    users = _create_demo_users()
    dimas, sari, hendra = users["dimas"], users["sari"], users["hendra"]
    arif, lina, maya, bayu = users["arif"], users["lina"], users["maya"], users["bayu"]
    ibs, bangsal, pmi = users["ibs"], users["bangsal"], users["pmi"]
    base_day = today()
    bag_counter = iter(range(240000, 999999, 7919))

    def at(days_ago: int, hour: int, minute: int = 0) -> datetime:
        moment = datetime.combine(base_day - timedelta(days=days_ago), dtime(hour, minute))
        return min(moment, datetime.combine(base_day, now().time()) - timedelta(minutes=1)) if days_ago == 0 else moment

    def receive(days_ago: int, hour: int, specs: list[tuple[str, str, int, int]], supplier: str = SUPPLIERS[0],
                examine: bool = True, unfit: int = 0) -> list[str]:
        """specs: (golongan, komponen, jumlah, umur saat diterima dalam hari)."""
        created: list[str] = []
        for group, component, count, age in specs:
            with frozen_clock(at(days_ago, hour, rnd.randint(0, 30))):
                collection = today() - timedelta(days=age)
                ids = receive_units(
                    dimas, supplier=supplier, bag_numbers=[f"K{next(bag_counter)}" for _ in range(count)],
                    abo=group[:-1], rhesus=group[-1], component=component, volume_ml=VOLUME[component],
                    collection_date=collection, received_date=today(),
                    expiry_date=collection + timedelta(days=SHELF_LIFE_DAYS[component]),
                    temperature=4.0 if component in ("WB", "PRC") else None, visual_ok=True,
                    donor_codes=[f"DN-{rnd.randint(10000, 99999)}" for _ in range(count)],
                )
            created.extend(ids)
        if examine:
            with frozen_clock(at(days_ago, hour + 1, 10)):
                for index, unit_id in enumerate(created):
                    if index < unfit:
                        examine_unit(sari, unit_id, abo_match=True, rh_match=True, checklist={}, result="Tidak layak",
                                     notes="Tampak hemolisis pada inspeksi visual")
                    else:
                        examine_unit(sari, unit_id, abo_match=True, rh_match=True,
                                     checklist={item: True for item in EXAM_CHECKLIST}, result="Layak")
        return created

    def request(days_ago: int, hour: int, actor: dict, number: int, group: str, component: str, qty: int,
                priority: str = "Biasa", unit: str | None = None) -> str:
        with frozen_clock(at(days_ago, hour)):
            return create_request(
                actor, patient_name=f"Pasien Demo {number:02d}", mrn=f"DEMO-{1200 + number * 37:06d}",
                birth_date=date(1960 + number, 1 + number % 12, 1 + number % 27), service_unit=unit or actor["service_unit"],
                doctor=actor["full_name"] if actor["role"] == ROLE_DOKTER else (
                    "dr. Arif Nugroho, Sp.OT" if actor["service_unit"] == SERVICE_UNITS[0] else "dr. Lina Marlina, Sp.PD"),
                diagnosis=rnd.choice(["Fraktur femur", "Anemia pasca operasi", "Perdarahan intraoperatif", "Trombositopenia"]),
                abo=group[:-1], rhesus=group[-1], component=component, quantity=qty, priority=priority,
                needed_date=today(), indication="Persiapan operasi / koreksi Hb (contoh dummy)", lab_value="Hb 7,8 g/dL",
                consent=True,
            )

    def approve_and_sample(request_id: str, days_ago: int, hour: int, nurse: dict, approver: dict = dimas) -> None:
        with frozen_clock(at(days_ago, hour, 10)):
            decide_request(approver, request_id, approve=True, form_complete=True)
        with frozen_clock(at(days_ago, hour, 20)):
            sample_id = collect_sample(nurse, request_id, identity_verified=True, label_ok=True)
        with frozen_clock(at(days_ago, hour, 40)):
            req = _get_request_public(request_id)
            receive_sample(sari, sample_id, criteria={item: True for item in SAMPLE_CRITERIA},
                           tested_abo=req["abo"], tested_rh=req["rhesus"])

    def crossmatch(request_id: str, days_ago: int, hour: int, results: list[str]) -> list[str]:
        allocated = []
        for offset, result in enumerate(results):
            with frozen_clock(at(days_ago, hour, 50 + offset)):
                unit = candidate_units(request_id)[0]
                record_crossmatch(sari, request_id, unit["unit_id"], result=result)
                if result == "Kompatibel":
                    allocated.append(unit["unit_id"])
        return allocated

    def issue(unit_ids: list[str], days_ago: int, hour: int, receiver: str) -> None:
        for offset, unit_id in enumerate(unit_ids):
            with frozen_clock(at(days_ago, hour, offset * 3)):
                issue_unit(dimas, unit_id, scanned_id=unit_id, checklist={item: True for item in ISSUE_CHECKLIST},
                           receiver_name=receiver)

    vitals = {"Tekanan darah": "120/80", "Nadi (x/menit)": "84", "Suhu (°C)": "36,7", "Respirasi (x/menit)": "18"}

    def transfuse(unit_ids: list[str], days_ago: int, hour: int, nurse: dict, partner: str) -> None:
        for unit_id in unit_ids:
            with frozen_clock(at(days_ago, hour, 5)):
                start_transfusion(nurse, unit_id, scanned_id=unit_id, identity_ok=True, second_verifier=partner,
                                  vitals_pre=vitals)
            with frozen_clock(at(days_ago, hour + 3, 0)):
                finish_transfusion(nurse, unit_id, vitals_15=vitals, vitals_post=vitals)

    # --- Pasokan dari UTD PMI (manifest pertama) ---
    with frozen_clock(at(13, 8)):
        sr1 = create_supply_request(dimas, supplier=SUPPLIERS[0], abo="O", rhesus="+", component="PRC", quantity=6,
                                    priority="Biasa", notes="Stok rutin mingguan")
    with frozen_clock(at(13, 9)):
        respond_supply_request(pmi, sr1, accept=True, note="Disiapkan hari ini")
        items = [
            {"bag_number": f"K{next(bag_counter)}", "donor_code": f"DN-{rnd.randint(10000, 99999)}", "abo": "O",
             "rhesus": "+", "component": "PRC", "volume_ml": 250, "collection_date": today() - timedelta(days=2),
             "expiry_date": today() + timedelta(days=33)}
            for _ in range(6)
        ]
        items[0]["donor_code"] = "DN-RECALL-01"
        mf1 = create_manifest(pmi, items=items, courier="Kurir UTD (dummy)", document_number="SJ/UTD/0412",
                              supply_request_id=sr1)
    with frozen_clock(at(12, 8)):
        rows = fetch_all("SELECT id FROM manifest_items WHERE manifest_id = ? ORDER BY id", (mf1,))
        received = receive_manifest(dimas, mf1, transport_temp=4.5, documents_ok=True,
                                    rejections={rows[-1]["id"]: "Segel kantong rusak"})
    with frozen_clock(at(12, 9)):
        for unit_id in received["accepted"]:
            examine_unit(sari, unit_id, abo_match=True, rh_match=True,
                         checklist={item: True for item in EXAM_CHECKLIST}, result="Layak")

    # --- Kronologis: penerimaan, permintaan, transfusi, pengembalian ---
    receive(12, 10, [("A+", "PRC", 3, 2), ("B+", "PRC", 2, 3), ("O+", "FFP", 2, 5), ("A+", "FFP", 2, 4)])
    receive(10, 9, [("B+", "PRC", 2, 2), ("AB+", "PRC", 2, 3), ("O+", "WB", 2, 1), ("B+", "WB", 1, 1),
                    ("A-", "FFP", 2, 6), ("O-", "PRC", 2, 4), ("AB-", "PRC", 1, 2)], supplier=SUPPLIERS[1])

    r1 = request(9, 8, arif, 1, "O+", "PRC", 2, "CITO")
    approve_and_sample(r1, 9, 8, maya, approver=hendra)
    issue(crossmatch(r1, 9, 9, ["Kompatibel", "Kompatibel"]), 9, 11, "Ns. Maya Lestari")
    transfuse(fetch_ids("SELECT unit_id FROM distributions WHERE request_id = ?", r1), 9, 12, maya, "Ns. Dewi Anggraini")

    receive(8, 8, [("O+", "PRC", 2, 25), ("A+", "PRC", 2, 3), ("O+", "PRC", 2, 2)])

    r2 = request(7, 9, lina, 2, "A+", "PRC", 1)
    approve_and_sample(r2, 7, 9, bayu)
    issue(crossmatch(r2, 7, 10, ["Kompatibel"]), 7, 11, "Ns. Bayu Saputra")
    transfuse(fetch_ids("SELECT unit_id FROM distributions WHERE request_id = ?", r2), 7, 12, bayu, "Ns. Rudi Hartono")

    receive(6, 9, [("B+", "TC", 1, 1), ("O+", "FFP", 2, 3), ("AB+", "FFP", 1, 2), ("A+", "PRC", 2, 2)])
    receive(6, 13, [("O+", "PRC", 1, 2)], unfit=1)

    r3 = request(5, 8, arif, 3, "B+", "PRC", 1)
    approve_and_sample(r3, 5, 8, maya)
    r3_units = crossmatch(r3, 5, 9, ["Kompatibel"])
    issue(r3_units, 5, 10, "Ns. Maya Lestari")
    with frozen_clock(at(5, 11, 0)):
        start_transfusion(maya, r3_units[0], scanned_id=r3_units[0], identity_ok=True,
                          second_verifier="Ns. Dewi Anggraini", vitals_pre=vitals)
    with frozen_clock(at(5, 11, 20)):
        rx = report_reaction(maya, r3_units[0], symptoms="Menggigil dan demam 38,4 °C pada menit ke-15",
                             severity="Ringan", actions_taken="Transfusi dihentikan, dokter dipanggil, antipiretik sesuai instruksi",
                             two_staff_check=True)

    receive(4, 8, [("A+", "TC", 1, 1), ("B-", "TC", 1, 0), ("O+", "PRC", 3, 4), ("B+", "PRC", 2, 3)])
    with frozen_clock(at(4, 10, 0)):
        review_reaction(hendra, rx, classification=REACTION_CLASSES[0], imputability="Kemungkinan besar",
                        reported_to_utd=False, conclusion="Clerical check sesuai, DAT negatif. Reaksi febris ringan.")

    r4 = request(3, 8, lina, 4, "O+", "PRC", 1)
    approve_and_sample(r4, 3, 8, bayu)
    r4_units = crossmatch(r4, 3, 9, ["Kompatibel"])
    issue(r4_units, 3, 10, "Ns. Bayu Saputra")
    with frozen_clock(at(3, 13, 0)):
        cancel_request(lina, r4, reason="Kebutuhan klinis selesai", notes="Hb membaik, transfusi tidak dilanjutkan")
    with frozen_clock(at(3, 13, 20)):
        return_unit(bayu, r4_units[0], reason="Transfusi batal (kebutuhan klinis selesai)", minutes_out=20,
                    condition_ok=True)

    with frozen_clock(at(2, 8)):
        r9 = create_request(bangsal, patient_name="Pasien Demo 13", mrn="DEMO-001645", service_unit="Bangsal Ortopedi",
                            doctor="dr. Lina Marlina, Sp.PD", diagnosis="Gangguan koagulasi", abo="AB", rhesus="-",
                            component="FFP", quantity=1, priority="Biasa", needed_date=today(),
                            indication="Koreksi koagulopati (contoh dummy)", consent=True)
    with frozen_clock(at(2, 9)):
        decide_request(hendra, r9, approve=False, reason="Hasil PT/APTT belum dilampirkan, mohon lengkapi indikasi")
    receive(2, 10, [("B+", "FFP", 2, 5), ("A+", "PRC", 2, 3), ("O-", "FFP", 1, 4), ("O+", "PRC", 2, 3)])
    receive(2, 15, [("O+", "PRC", 1, 2)], examine=False)

    r5 = request(1, 8, arif, 5, "O+", "PRC", 2)
    approve_and_sample(r5, 1, 8, maya)
    crossmatch(r5, 1, 9, ["Kompatibel", "Inkompatibel"])

    r11 = request(0, 2, ibs, 11, "A+", "PRC", 1)
    approve_and_sample(r11, 0, 2, maya)
    issue(crossmatch(r11, 0, 3, ["Kompatibel"]), 0, 4, "Ns. Maya Lestari")

    r6 = request(0, 3, arif, 6, "O+", "PRC", 1)
    approve_and_sample(r6, 0, 3, maya)
    crossmatch(r6, 0, 4, ["Kompatibel"])

    r10 = request(0, 4, lina, 10, "B+", "PRC", 1)
    with frozen_clock(at(0, 4, 10)):
        decide_request(dimas, r10, approve=True, form_complete=True)
    with frozen_clock(at(0, 4, 20)):
        sample_id = collect_sample(bayu, r10, identity_verified=True, label_ok=True)
    with frozen_clock(at(0, 4, 40)):
        receive_sample(sari, sample_id, criteria={**{item: True for item in SAMPLE_CRITERIA}, "Tidak hemolisis": False},
                       tested_abo="B", tested_rh="+", notes="Sampel tampak hemolisis")

    r7 = request(0, 5, arif, 7, "O+", "PRC", 2, "CITO")
    with frozen_clock(at(0, 5, 15)):
        collect_sample(maya, r7, identity_verified=True, label_ok=True)
    request(0, 6, bangsal, 8, "A-", "TC", 1)

    # --- Pemusnahan, pasokan UTD & recall contoh ---
    with frozen_clock(at(0, 6, 30)):
        unfit_unit = fetch_one("SELECT unit_id FROM blood_units WHERE status = ? LIMIT 1", (TIDAK_LAYAK,))
        if unfit_unit:
            propose_disposal(dimas, unfit_unit["unit_id"], reason="Tidak layak: tampak hemolisis",
                             report_number="BA/BDRS/2026/014", witness="Sari Wulandari", method=DISPOSAL_METHODS[0])
        create_supply_request(dimas, supplier=SUPPLIERS[0], abo="A", rhesus="-", component="TC", quantity=2,
                              priority="CITO", notes="Untuk permintaan bangsal, stok kosong")
        sr3 = create_supply_request(hendra, supplier=SUPPLIERS[0], abo="O", rhesus="+", component="PRC", quantity=4,
                                    priority="Biasa", notes="Stok rutin")
    with frozen_clock(at(0, 6, 45)):
        respond_supply_request(pmi, sr3, accept=True)
        create_manifest(pmi, items=[
            {"bag_number": f"K{next(bag_counter)}", "donor_code": f"DN-{rnd.randint(10000, 99999)}", "abo": "O",
             "rhesus": "+", "component": "PRC", "volume_ml": 250, "collection_date": today() - timedelta(days=1),
             "expiry_date": today() + timedelta(days=34)} for _ in range(3)
        ], courier="Kurir UTD (dummy)", document_number="SJ/UTD/0419", supply_request_id=sr3)
    with frozen_clock(at(0, 6, 50)):
        issue_recall(pmi, reason="Donor melaporkan hasil uji susulan reaktif (contoh dummy)", donor_code="DN-RECALL-01")
    receive(0, 7, [("A-", "PRC", 1, 2), ("O+", "FFP", 1, 3), ("B+", "TC", 1, 2)], examine=False)


def _get_request_public(request_id: str) -> dict[str, Any]:
    with connect_db() as connection:
        return dict(_get_request(connection, request_id))


def fetch_ids(sql: str, *params: Any) -> list[str]:
    return [row["unit_id"] for row in fetch_all(sql, params)]
