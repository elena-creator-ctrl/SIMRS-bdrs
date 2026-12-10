"""Fitur tambahan: pencatatan manual suhu penyimpanan darah.

Alurnya:
    1. Petugas memilih alat dan mengisi suhu yang terbaca.
    2. Sistem membandingkan dengan batas suhu alat tersebut.
    3. Bila di luar batas: tindakan WAJIB diisi dan notifikasi dikirim ke bank darah.

Modul ini memakai tabel sendiri (suhu_log) dan tidak mengubah status kantong darah.
"""
from __future__ import annotations

import math
from datetime import timedelta
from typing import Any

import pandas as pd
import streamlit as st

import bdrs_notif as N
import bdrs_store as S
import bdrs_ui as U

# Batas suhu (minimum, maksimum) dalam °C. None = tidak ada batas bawah.
# Acuan: Permenkes 91/2015. Cocokkan dengan SOP rumah sakit sebelum dipakai.
DEVICES: dict[str, tuple[float | None, float]] = {
    "Blood bank refrigerator 1": (2.0, 6.0),     # WB & PRC
    "Blood bank refrigerator 2": (2.0, 6.0),     # WB & PRC
    "Platelet agitator": (20.0, 24.0),           # TC (trombosit)
    "Freezer plasma −30 °C": (None, -25.0),      # FFP & Cryo
}
NEAR_MARGIN = 0.5   # °C: dalam jarak ini dari batas, suhu dianggap mendekati batas
NORMAL = "Normal"
OUT_OF_RANGE = "Di luar batas"

# Catatan suhu bersifat append-only (tidak bisa diubah/dihapus), sama seperti audit log.
SCHEMA = """
CREATE TABLE IF NOT EXISTS suhu_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT, recorded_at TEXT NOT NULL, device TEXT NOT NULL,
    temperature REAL NOT NULL, status TEXT NOT NULL, action_taken TEXT,
    recorded_by TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS suhu_no_update BEFORE UPDATE ON suhu_log
BEGIN SELECT RAISE(ABORT, 'Catatan suhu bersifat append-only'); END;
CREATE TRIGGER IF NOT EXISTS suhu_no_delete BEFORE DELETE ON suhu_log
BEGIN SELECT RAISE(ABORT, 'Catatan suhu bersifat append-only'); END;
"""


def init_table() -> None:
    """Membuat tabel suhu bila belum ada. Aman untuk database lama."""
    with S.connect_db() as connection:
        connection.executescript(SCHEMA)


def range_text(device: str) -> str:
    low, high = DEVICES[device]
    return f"≤ {high:g} °C" if low is None else f"{low:g} – {high:g} °C"


def temperature_status(device: str, temperature: float) -> str:
    low, high = DEVICES[device]
    inside = temperature <= high and (low is None or temperature >= low)
    return NORMAL if inside else OUT_OF_RANGE


def limit_warning(device: str, temperature: float) -> tuple[str, str] | None:
    """Pesan pop-up bila suhu di luar atau hampir menyentuh batas. None bila aman."""
    low, high = DEVICES[device]
    if temperature_status(device, temperature) == OUT_OF_RANGE:
        return ("danger", f"{device}: {temperature:g} °C di luar batas ({range_text(device)}). "
                          "Segera lakukan tindakan dan pastikan kantong aman.")
    near_high = high - temperature <= NEAR_MARGIN
    near_low = low is not None and temperature - low <= NEAR_MARGIN
    if near_high or near_low:
        side = "batas atas" if near_high else "batas bawah"
        return ("warning", f"{device}: {temperature:g} °C mendekati {side} ({range_text(device)}). Pantau dan periksa alat.")
    return None


def record_temperature(actor: dict, *, device: str, temperature: float | None, action_taken: str = "") -> str:
    """Menyimpan satu catatan suhu dan mengembalikan statusnya."""
    # Langkah 1: periksa hak akses dan isian.
    S._require(actor, "suhu.record")
    if device not in DEVICES:
        raise S.WorkflowError("Alat penyimpanan tidak dikenal.")
    if temperature is None or not math.isfinite(temperature) or not -100 <= temperature <= 60:
        raise S.WorkflowError("Isi suhu yang valid (antara -100 dan 60 °C).")

    # Langkah 2: tentukan status.
    status = temperature_status(device, temperature)
    action_taken = action_taken.strip()
    if status == OUT_OF_RANGE and not action_taken:
        raise S.WorkflowError(f"Suhu di luar batas ({range_text(device)}). Tuliskan tindakan yang dilakukan.")

    # Langkah 3: simpan, catat di audit log, dan kirim notifikasi bila perlu.
    with S.connect_db() as connection:
        connection.execute(
            """INSERT INTO suhu_log(recorded_at, device, temperature, status, action_taken, recorded_by)
               VALUES(?, ?, ?, ?, ?, ?)""",
            (S.ts(), device, float(temperature), status, action_taken, actor["full_name"]))
        S._audit(connection, actor, "Catat suhu penyimpanan", "suhu", device, f"{temperature:g} °C · {status}")
        if status == OUT_OF_RANGE:
            S._notify(connection, "Suhu", f"Suhu di luar batas: {device}",
                      f"{temperature:g} °C (batas {range_text(device)}) · {action_taken}", page="suhu")
    return status


def latest_temperatures() -> dict[str, dict[str, Any]]:
    """Catatan terakhir untuk setiap alat."""
    rows = S.fetch_all("SELECT * FROM suhu_log WHERE id IN (SELECT MAX(id) FROM suhu_log GROUP BY device)")
    return {row["device"]: row for row in rows}


def temperature_history(device: str, days: int = 7) -> list[dict[str, Any]]:
    start = S.today() - timedelta(days=days - 1)
    return S.fetch_all("SELECT * FROM suhu_log WHERE device = ? AND recorded_at >= ? ORDER BY id DESC",
                       (device, f"{start} 00:00:00"))


def _device_cards() -> None:
    latest = latest_temperatures()
    cards = []
    for device in DEVICES:
        row = latest.get(device)
        if row is None:
            cards.append((device, "–", f"belum ada catatan · batas {range_text(device)}", "gray"))
            continue
        recorded_today = S.parse_ts(row["recorded_at"]).date() == S.today()
        tone = "red" if row["status"] == OUT_OF_RANGE else ("green" if recorded_today else "amber")
        note = U.fmt_time(row["recorded_at"]) if recorded_today else "belum dicatat hari ini"
        cards.append((device, f'{row["temperature"]:g} °C', f'{row["status"]} · {note}', tone))
    U.kpi_row(cards)


def _input_form(me: dict) -> None:
    # Nomor ini dinaikkan setelah berhasil simpan agar formulir kembali kosong.
    number = st.session_state.get("suhu_form_no", 0)
    with U.panel("suhu_input", "Catat suhu"):
        with st.form(f"suhu_{number}"):
            device = st.selectbox("Alat", list(DEVICES), format_func=lambda d: f"{d} ({range_text(d)})",
                                  key=f"suhu_device_{number}")
            temperature = st.number_input("Suhu terbaca (°C)", value=None, step=0.1, format="%.1f",
                                          key=f"suhu_value_{number}")
            action = st.text_area("Tindakan (wajib bila di luar batas)", key=f"suhu_action_{number}")
            if st.form_submit_button("Simpan", type="primary"):
                if U.act(lambda: record_temperature(me, device=device, temperature=temperature, action_taken=action),
                         lambda status: f"Suhu dicatat: {status}")[0]:
                    # Langkah: simpan pesan pop-up; ditampilkan setelah halaman dimuat ulang.
                    st.session_state["suhu_popup"] = limit_warning(device, float(temperature))
                    # Pengingat umum untuk catatan ini tidak perlu muncul lagi (sudah ada pop-up di atas).
                    row = latest_temperatures().get(device)
                    if row:
                        st.session_state.setdefault("popup_seen", set()).add(f"suhu-out:{device}:{row['id']}")
                    st.session_state["suhu_form_no"] = number + 1
                    st.rerun()


def page_suhu() -> None:
    me = U.user()
    init_table()
    U.page_title("Suhu penyimpanan darah", "Pencatatan manual suhu kulkas, agitator, dan freezer", "Operasional")
    popup = st.session_state.pop("suhu_popup", None)
    if popup:
        level, text = popup
        N.show([{"level": level, "tag": "Suhu penyimpanan", "text": text}])
    _device_cards()
    st.write("")

    if S.can(me, "suhu.record"):
        left, right = st.columns([2, 3])
        with left:
            _input_form(me)
    else:
        right = st.container()

    with right:
        with U.panel("suhu_history", "Riwayat 7 hari"):
            device = st.selectbox("Alat yang ditampilkan", list(DEVICES), key="suhu_history_device")
            rows = temperature_history(device)
            if len(rows) > 1:
                chart = pd.DataFrame({"Waktu": [S.parse_ts(r["recorded_at"]) for r in rows],
                                      "Suhu (°C)": [r["temperature"] for r in rows]})
                st.line_chart(chart, x="Waktu", y="Suhu (°C)", color="#C8102E")
            U.table(rows, {"recorded_at": "Waktu", "temperature": "Suhu (°C)", "status": "Status",
                           "action_taken": "Tindakan", "recorded_by": "Petugas"}, key="suhu_tbl",
                    empty="Belum ada catatan.", formatters={"recorded_at": U.fmt_time})
            st.download_button("Ekspor CSV", S.to_csv(rows), f"suhu_{S.today()}.csv", "text/csv",
                               icon=":material/download:", disabled=not rows, key="suhu_csv",
                               on_click=lambda: S.log_access(me, "ekspor catatan suhu"))
