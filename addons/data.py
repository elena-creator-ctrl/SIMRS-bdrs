"""Query BACA-SAJA untuk halaman add-on.

Semua fungsi di sini hanya menjalankan SELECT ke tabel milik aplikasi asli
(blood_units, distributions, blood_requests, disposals, examinations, ...).
Tidak ada INSERT/UPDATE/DELETE di file ini.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

import bdrs_store as S

STORAGE = tuple(S.IN_STORAGE_STATUSES)
_IN = ",".join("?" * len(STORAGE))


def _table_exists(name: str) -> bool:
    return S.fetch_one("SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)) is not None


# --------------------------------------------------------------------------
# Peta penyimpanan & kalender
# --------------------------------------------------------------------------
def storage_units() -> list[dict[str, Any]]:
    """Kantong yang masih berada di bank darah (karantina s/d dikembalikan)."""
    return S.fetch_all(
        f"""SELECT unit_id, bag_number, abo, rhesus, component, location, status, expiry_date, received_at,
                   recall_flag, allocated_request_id
            FROM blood_units WHERE status IN ({_IN}) ORDER BY location, expiry_date, unit_id""", STORAGE)


def expiry_window(days: int = 30) -> list[dict[str, Any]]:
    """Kantong di penyimpanan yang kedaluwarsa sebelum (hari ini + days)."""
    limit = str(S.today() + timedelta(days=days - 1))
    return S.fetch_all(
        f"""SELECT unit_id, bag_number, abo, rhesus, component, location, status, expiry_date
            FROM blood_units WHERE status IN ({_IN}) AND expiry_date <= ? ORDER BY expiry_date, unit_id""",
        (*STORAGE, limit))


# --------------------------------------------------------------------------
# Analitik
# --------------------------------------------------------------------------
def issued_since(start: date) -> list[dict[str, Any]]:
    """Kantong keluar (tidak termasuk yang dikembalikan) sejak tanggal tertentu."""
    return S.fetch_all(
        """SELECT d.issued_at, d.service_unit, u.abo || u.rhesus AS grp, u.component
           FROM distributions d JOIN blood_units u ON u.unit_id = d.unit_id
           WHERE d.issued_at >= ? AND d.outcome != ?""", (str(start), S.DIKEMBALIKAN))


def requests_since(start: date) -> list[dict[str, Any]]:
    return S.fetch_all(
        """SELECT id, status, service_unit, priority, component, quantity, created_at
           FROM blood_requests WHERE created_at >= ?""", (str(start),))


def turnaround_since(start: date) -> list[dict[str, Any]]:
    """Waktu dari permintaan dibuat sampai kantong pertama dikeluarkan."""
    rows = S.fetch_all(
        """SELECT r.id, r.priority, r.created_at, MIN(d.issued_at) AS first_issue
           FROM blood_requests r JOIN distributions d ON d.request_id = r.id
           WHERE r.created_at >= ? GROUP BY r.id""", (str(start),))
    for row in rows:
        made, issued = S.parse_ts(row["created_at"]), S.parse_ts(row["first_issue"])
        row["hours"] = round((issued - made).total_seconds() / 3600, 1) if made and issued else None
    return [row for row in rows if row["hours"] is not None and row["hours"] >= 0]


def disposals_since(start: date) -> list[dict[str, Any]]:
    return S.fetch_all(
        """SELECT p.reason, p.decided_at, u.component, u.abo || u.rhesus AS grp
           FROM disposals p JOIN blood_units u ON u.unit_id = p.unit_id
           WHERE p.status = 'Disetujui' AND p.decided_at >= ?""", (str(start),))


# --------------------------------------------------------------------------
# Ringkasan shift
# --------------------------------------------------------------------------
def shift_summary(since: datetime) -> dict[str, Any]:
    mark = S.ts(since)

    def count(sql: str, params: tuple = ()) -> int:
        return S.fetch_one(sql, params)["n"]

    summary: dict[str, Any] = {
        "received": count("SELECT COUNT(*) AS n FROM blood_units WHERE received_at >= ?", (mark,)),
        "examined": count("SELECT COUNT(*) AS n FROM examinations WHERE examined_at >= ?", (mark,)),
        "rejected_exam": count("SELECT COUNT(*) AS n FROM examinations WHERE examined_at >= ? AND result != 'Layak'",
                               (mark,)),
        "issued": count("SELECT COUNT(*) AS n FROM distributions WHERE issued_at >= ?", (mark,)),
        "returned": count("SELECT COUNT(*) AS n FROM distributions WHERE outcome = ? AND outcome_at >= ?",
                          (S.DIKEMBALIKAN, mark)),
        "new_requests": count("SELECT COUNT(*) AS n FROM blood_requests WHERE created_at >= ?", (mark,)),
        "new_cito": count("SELECT COUNT(*) AS n FROM blood_requests WHERE created_at >= ? AND priority = 'CITO'", (mark,)),
        "pending": S.menu_badges(),
        "kpi": S.dashboard_kpis(),
        "stock": S.stock_by_group(),
        "settings": S.get_settings(),
        "suhu_out": None,
    }
    if _table_exists("suhu_log"):  # fitur suhu dari tim (bdrs_suhu.py), dibaca bila ada
        summary["suhu_out"] = count(
            "SELECT COUNT(*) AS n FROM suhu_log WHERE recorded_at >= ? AND status = 'Di luar batas'", (mark,))
    return summary


# --------------------------------------------------------------------------
# Mode monitor
# --------------------------------------------------------------------------
def active_requests(limit: int = 8) -> list[dict[str, Any]]:
    return S.fetch_all(
        """SELECT id, service_unit, abo, rhesus, component, quantity, priority, status, created_at
           FROM blood_requests WHERE status IN (?, ?, ?)
           ORDER BY CASE priority WHEN 'CITO' THEN 0 ELSE 1 END, created_at LIMIT ?""",
        (S.REQ_MENUNGGU, S.REQ_DISETUJUI, S.REQ_SIAP, limit))


def expiring_soon(days: int = 1) -> list[dict[str, Any]]:
    limit = str(S.today() + timedelta(days=days))
    return S.fetch_all(
        f"""SELECT unit_id, abo, rhesus, component, location, expiry_date FROM blood_units
            WHERE status IN ({_IN}) AND expiry_date <= ? ORDER BY expiry_date, unit_id""", (*STORAGE, limit))


# --------------------------------------------------------------------------
# Papan permintaan ruangan & kebutuhan stok untuk UTD PMI
# --------------------------------------------------------------------------
def ward_active_requests(service_unit: str) -> list[dict[str, Any]]:
    """Permintaan aktif satu unit layanan + progres kantongnya."""
    closed = tuple(S.REQ_CLOSED)
    rows = S.fetch_all(
        f"""SELECT r.id, p.name AS patient_name, p.mrn, r.abo, r.rhesus, r.component, r.quantity, r.priority,
                   r.status, r.sample_status, r.created_at
            FROM blood_requests r JOIN patients p ON p.id = r.patient_id
            WHERE r.service_unit = ? AND r.status NOT IN ({",".join("?" * len(closed))})
            ORDER BY CASE r.priority WHEN 'CITO' THEN 0 ELSE 1 END, r.created_at""", (service_unit, *closed))
    for row in rows:
        row["progress"] = S.request_progress(row["id"])
    return rows


def ward_done_today(service_unit: str) -> int:
    return S.fetch_one(
        "SELECT COUNT(*) AS n FROM blood_requests WHERE service_unit = ? AND status = ? AND created_at >= ?",
        (service_unit, S.REQ_SELESAI, str(S.today())))["n"]


def supply_open(supplier: str) -> list[dict[str, Any]]:
    return S.fetch_all(
        """SELECT id, abo || rhesus AS grp, component, quantity, priority, status, created_at FROM supply_requests
           WHERE supplier = ? AND status IN ('Menunggu UTD', 'Diproses UTD') ORDER BY created_at""", (supplier,))
