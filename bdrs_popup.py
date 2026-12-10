"""Fitur tambahan: pop-up (kartu melayang, lihat bdrs_notif.py) peringatan stok kritis dan suhu penyimpanan.

Alurnya:
    1. collect_alerts() mengumpulkan peringatan dari data (hanya membaca database).
    2. show_popups() menampilkan tiap peringatan sebagai pop-up, MAKSIMAL SEKALI per sesi login per hari.
       Setelah ditutup, pop-up tidak muncul lagi sampai login berikutnya.
"""
from __future__ import annotations

from typing import Any

import streamlit as st

import bdrs_notif as N
import bdrs_perkiraan as F
import bdrs_store as S
import bdrs_suhu as T

POPUP_ROLES = set(S.BDRS_ROLES) | {S.ROLE_ADMIN}   # peran yang melihat pop-up
MAX_POPUPS = 4            # lebih dari ini diringkas jadi satu pop-up


def collect_alerts() -> list[dict[str, str]]:
    """Mengembalikan daftar peringatan: {key, icon, text}. Yang paling berbahaya di urutan awal."""
    alerts: list[dict[str, str]] = []
    day = str(S.today())

    # Langkah 1: suhu terakhir tiap alat di luar batas.
    T.init_table()
    latest = T.latest_temperatures()
    for device in T.DEVICES:
        row = latest.get(device)
        if row and row["status"] == T.OUT_OF_RANGE:
            alerts.append({"key": f"suhu-out:{device}:{row['id']}", "level": "danger", "tag": "Suhu penyimpanan",
                           "text": f"Suhu {device} di luar batas: {row['temperature']:g} °C "
                                   f"(batas {T.range_text(device)})"})

    # Langkah 2: stok habis atau kritis (status "Data kurang" tidak ditampilkan).
    rows, _ = F.stock_forecast(14)
    for row in rows:
        if row["status"] in ("Habis", "Kritis"):
            detail = "habis" if row["status"] == "Habis" else f"cukup ±{row['days_cover']:g} hari"
            alerts.append({"key": f"stok:{row['group']}:{row['component']}:{row['status']}:{day}",
                           "level": "danger" if row["status"] == "Habis" else "warning", "tag": "Stok darah",
                           "text": f"Stok {row['group']} {row['component']} {detail}"})

    return alerts


def show_popups(me: dict[str, Any]) -> None:
    """Menampilkan pop-up yang belum pernah tampil pada sesi ini."""
    if me.get("role") not in POPUP_ROLES:
        return
    seen: set[str] = st.session_state.setdefault("popup_seen", set())
    new = [alert for alert in collect_alerts() if alert["key"] not in seen]
    if not new:
        return
    shown = new if len(new) <= MAX_POPUPS else new[:MAX_POPUPS - 1]
    cards = list(shown)
    if len(new) > len(shown):
        cards.append({"level": "info", "tag": "Peringatan lain",
                      "text": f"Dan {len(new) - len(shown)} peringatan lain. Lihat menu Perkiraan stok dan Suhu penyimpanan."})
    N.show(cards)
    seen.update(alert["key"] for alert in new)
