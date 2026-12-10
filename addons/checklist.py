"""Checklist harian petugas bank darah (add-on).

Memakai tabel SENDIRI berawalan `addon_` yang dibuat bila belum ada.
Tabel milik aplikasi asli tidak diubah. Centang bersifat append-only
(tidak bisa dihapus/diubah) dan tidak bisa dobel per tanggal + shift + tugas.
"""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta
from typing import Any

import bdrs_store as S

SCHEMA = """
CREATE TABLE IF NOT EXISTS addon_checklist_items(
    id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT NOT NULL UNIQUE, active INTEGER NOT NULL DEFAULT 1,
    created_by TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS addon_checklist_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, work_date TEXT NOT NULL, shift TEXT NOT NULL,
    item_id INTEGER NOT NULL REFERENCES addon_checklist_items(id), done_by TEXT NOT NULL, done_at TEXT NOT NULL,
    note TEXT, UNIQUE(work_date, shift, item_id));
CREATE TRIGGER IF NOT EXISTS addon_checklist_no_update BEFORE UPDATE ON addon_checklist_log
BEGIN SELECT RAISE(ABORT, 'Catatan checklist bersifat append-only'); END;
CREATE TRIGGER IF NOT EXISTS addon_checklist_no_delete BEFORE DELETE ON addon_checklist_log
BEGIN SELECT RAISE(ABORT, 'Catatan checklist bersifat append-only'); END;
"""

# Nilai contoh — sesuaikan dengan jadwal dan SOP Bank Darah.
SHIFTS = [("Pagi", dtime(7, 0)), ("Siang", dtime(14, 0)), ("Malam", dtime(21, 0))]
DEFAULT_ITEMS = [
    "Cek dan catat suhu semua alat penyimpanan",
    "Cek kantong mendekati kedaluwarsa dan tandai prioritas FEFO",
    "Pastikan rak karantina tertata dan setiap kantong berlabel",
    "Cek kebersihan blood bank refrigerator dan agitator",
    "Cek ketersediaan reagen dan bahan habis pakai",
    "Selesaikan serah terima shift (Ringkasan shift)",
]
CAN_TICK = {S.ROLE_PETUGAS, S.ROLE_KEPALA}
CAN_MANAGE = {S.ROLE_KEPALA}


def init_tables() -> None:
    with S.connect_db() as connection:
        connection.executescript(SCHEMA)
        if connection.execute("SELECT COUNT(*) FROM addon_checklist_items").fetchone()[0] == 0:
            for label in DEFAULT_ITEMS:
                connection.execute(
                    "INSERT INTO addon_checklist_items(label, created_by, created_at) VALUES(?, ?, ?)",
                    (label, "Sistem (contoh)", S.ts()))


def current_shift(moment: datetime | None = None) -> tuple[date, str]:
    """Tanggal kerja dan nama shift untuk waktu tertentu. Shift malam berlanjut ke pagi berikutnya."""
    moment = moment or S.now()
    clock = moment.time()
    if clock < SHIFTS[0][1]:
        return (moment.date() - timedelta(days=1), SHIFTS[-1][0])
    name = SHIFTS[0][0]
    for shift_name, start in SHIFTS:
        if clock >= start:
            name = shift_name
    return moment.date(), name


def shift_start(work_date: date, shift: str) -> datetime:
    start = dict(SHIFTS)[shift]
    return datetime.combine(work_date, start)


def items(active_only: bool = True) -> list[dict[str, Any]]:
    sql = "SELECT * FROM addon_checklist_items" + (" WHERE active = 1" if active_only else "") + " ORDER BY id"
    return S.fetch_all(sql)


def done_map(work_date: date, shift: str) -> dict[int, dict[str, Any]]:
    rows = S.fetch_all("SELECT * FROM addon_checklist_log WHERE work_date = ? AND shift = ?", (str(work_date), shift))
    return {row["item_id"]: row for row in rows}


def tick(actor: dict, item_id: int, note: str = "") -> None:
    if actor["role"] not in CAN_TICK:
        raise S.WorkflowError("Hanya petugas atau kepala bank darah yang dapat mengisi checklist.")
    work_date, shift = current_shift()
    with S.connect_db() as connection:
        item = connection.execute("SELECT * FROM addon_checklist_items WHERE id = ? AND active = 1", (item_id,)).fetchone()
        if item is None:
            raise S.WorkflowError("Tugas tidak ditemukan atau sudah dinonaktifkan.")
        exists = connection.execute(
            "SELECT 1 FROM addon_checklist_log WHERE work_date = ? AND shift = ? AND item_id = ?",
            (str(work_date), shift, item_id)).fetchone()
        if exists:
            raise S.WorkflowError("Tugas ini sudah dicentang pada shift ini.")
        connection.execute(
            "INSERT INTO addon_checklist_log(work_date, shift, item_id, done_by, done_at, note) VALUES(?, ?, ?, ?, ?, ?)",
            (str(work_date), shift, item_id, actor["full_name"], S.ts(), note.strip()))
        S._audit(connection, actor, "Checklist harian", "checklist", str(item_id), f"{shift} {work_date}: {item['label']}")


def add_item(actor: dict, label: str) -> None:
    if actor["role"] not in CAN_MANAGE:
        raise S.WorkflowError("Hanya Kepala Bank Darah yang dapat mengubah daftar tugas.")
    label = " ".join(label.split())
    if not 5 <= len(label) <= 120:
        raise S.WorkflowError("Nama tugas 5–120 karakter.")
    with S.connect_db() as connection:
        if connection.execute("SELECT 1 FROM addon_checklist_items WHERE label = ?", (label,)).fetchone():
            raise S.WorkflowError("Tugas dengan nama itu sudah ada.")
        connection.execute("INSERT INTO addon_checklist_items(label, created_by, created_at) VALUES(?, ?, ?)",
                           (label, actor["full_name"], S.ts()))
        S._audit(connection, actor, "Tambah tugas checklist", "checklist", label, "")


def set_active(actor: dict, item_id: int, active: bool) -> None:
    """Menonaktifkan/mengaktifkan tugas (tidak menghapus, riwayat tetap ada)."""
    if actor["role"] not in CAN_MANAGE:
        raise S.WorkflowError("Hanya Kepala Bank Darah yang dapat mengubah daftar tugas.")
    with S.connect_db() as connection:
        connection.execute("UPDATE addon_checklist_items SET active = ? WHERE id = ?", (1 if active else 0, item_id))
        S._audit(connection, actor, "Ubah status tugas checklist", "checklist", str(item_id),
                 "aktif" if active else "nonaktif")


def history(days: int = 7) -> list[dict[str, Any]]:
    """Kepatuhan per tanggal + shift untuk beberapa hari terakhir."""
    total = len(items())
    start = S.today() - timedelta(days=days - 1)
    rows = S.fetch_all(
        """SELECT work_date, shift, COUNT(*) AS n FROM addon_checklist_log WHERE work_date >= ?
           GROUP BY work_date, shift ORDER BY work_date DESC""", (str(start),))
    for row in rows:
        row["total"] = total
        row["pct"] = round(row["n"] * 100 / total) if total else 0
    return rows
