"""Fitur tambahan: perkiraan stok darah habis.

Rumus sederhana:
    rata-rata pakai per hari = kantong keluar dalam periode / jumlah hari
    perkiraan cukup (hari)   = stok tersedia / rata-rata pakai per hari

Contoh: stok 12 kantong, rata-rata keluar 4 per hari -> cukup 3 hari.
Modul ini HANYA MEMBACA database, tidak mengubah data apa pun.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Any

import pandas as pd
import streamlit as st

import bdrs_store as S
import bdrs_tombol_utd as TU
import bdrs_ui as U

# Nilai contoh, sesuaikan dengan SOP rumah sakit.
PERIOD_CHOICES = [7, 14, 30]   # pilihan lama data pemakaian (hari)
MIN_ISSUED = 2                 # di bawah ini data dianggap terlalu sedikit
CRITICAL_DAYS = 2              # cukup <= 2 hari  -> Kritis
WARNING_DAYS = 5               # cukup <= 5 hari  -> Waspada
STATUS_ORDER = ["Habis", "Kritis", "Waspada", "Aman", "Data kurang"]


def stock_status(available: int, used: int, days_cover: float | None) -> str:
    """Menentukan label status dari stok, pemakaian, dan perkiraan hari."""
    if available == 0:
        return "Habis"
    if days_cover is None or used < MIN_ISSUED:
        return "Data kurang"
    if days_cover <= CRITICAL_DAYS:
        return "Kritis"
    if days_cover <= WARNING_DAYS:
        return "Waspada"
    return "Aman"


def stock_forecast(period_days: int = 14) -> tuple[list[dict[str, Any]], int]:
    """Mengembalikan (baris perkiraan, jumlah hari yang benar-benar dipakai)."""
    today = S.today()

    # Langkah 1: kalau sistem baru berjalan 5 hari, jangan dibagi 14.
    first = S.fetch_one("SELECT MIN(received_at) AS t FROM blood_units")["t"]
    if first:
        age_days = (today - S.parse_ts(first).date()).days + 1
        period_days = max(1, min(period_days, age_days))
    start = today - timedelta(days=period_days - 1)

    # Langkah 2: hitung kantong keluar (yang dikembalikan tidak dihitung).
    used = {(row["grp"], row["component"]): row["n"] for row in S.fetch_all(
        """SELECT u.abo || u.rhesus AS grp, u.component, COUNT(*) AS n
           FROM distributions d JOIN blood_units u ON u.unit_id = d.unit_id
           WHERE d.issued_at >= ? AND d.outcome != ?
           GROUP BY grp, u.component""", (f"{start} 00:00:00", S.DIKEMBALIKAN))}

    # Langkah 3: stok tersedia yang akan segera kedaluwarsa.
    limit = today + timedelta(days=S.get_settings()["near_expiry_days"])
    expiring = {(row["grp"], row["component"]): row["n"] for row in S.fetch_all(
        """SELECT abo || rhesus AS grp, component, COUNT(*) AS n FROM blood_units
           WHERE status = ? AND recall_flag = 0 AND expiry_date >= ? AND expiry_date <= ?
           GROUP BY grp, component""", (S.TERSEDIA, str(today), str(limit)))}

    # Langkah 4: gabungkan dengan stok tersedia (perhitungan sama dengan dashboard).
    rows = []
    for stock in S.stock_matrix():
        group = stock["Golongan"]
        for component in S.COMPONENTS:
            available = stock[component]
            issued = used.get((group, component), 0)
            if available == 0 and issued == 0:
                continue  # tidak ada stok dan tidak pernah dipakai pada periode ini
            average = issued / period_days
            days_cover = available / average if issued >= MIN_ISSUED else None
            rows.append({
                "group": group,
                "component": component,
                "available": available,
                "used": issued,
                "average": round(average, 2),
                "days_cover": None if days_cover is None else round(days_cover, 1),
                "expiring": expiring.get((group, component), 0),
                "status": stock_status(available, issued, days_cover),
            })

    # Langkah 5: yang paling mendesak tampil paling atas.
    rows.sort(key=lambda r: (STATUS_ORDER.index(r["status"]),
                             r["days_cover"] if r["days_cover"] is not None else 9999))
    return rows, period_days


def page_perkiraan() -> None:
    U.page_title("Perkiraan stok habis", "Berapa lama stok cukup bila pemakaian sama seperti beberapa hari terakhir",
                 "Operasional")
    choice = st.selectbox("Dasar perhitungan", PERIOD_CHOICES, index=1,
                          format_func=lambda d: f"{d} hari terakhir", key="fc_period")
    rows, days_used = stock_forecast(choice)

    count = {status: sum(1 for r in rows if r["status"] == status) for status in STATUS_ORDER}
    U.kpi_row([("Habis", count["Habis"], "kombinasi gol. & komponen", "red"),
               ("Kritis", count["Kritis"], f"cukup ≤ {CRITICAL_DAYS} hari", "red"),
               ("Waspada", count["Waspada"], f"cukup ≤ {WARNING_DAYS} hari", "amber"),
               ("Aman", count["Aman"], f"cukup > {WARNING_DAYS} hari", "green")])
    st.write("")

    with U.panel("fc", "Rincian per golongan & komponen", f"Dihitung dari {days_used} hari data pemakaian"):
        U.table(rows, {"group": "Gol.", "component": "Komponen", "status": "Status", "available": "Stok tersedia",
                       "used": "Keluar", "average": "Rata-rata / hari", "days_cover": "Cukup (hari)",
                       "expiring": "Segera kedaluwarsa"}, key="fc_tbl", empty="Belum ada stok maupun pemakaian.",
                formatters={"days_cover": lambda v: "–" if pd.isna(v) else f"{v:g}"})
    st.caption(f"Ini perkiraan kasar, bukan prediksi kebutuhan klinis. \"Data kurang\" berarti keluar kurang dari "
               f"{MIN_ISSUED} kantong pada periode ini. Kantong yang segera kedaluwarsa masih ikut dihitung sebagai stok.")
    # Tombol tetesan darah di sisi kanan -> langsung ke menu Pasokan UTD.
    TU.show_button()
