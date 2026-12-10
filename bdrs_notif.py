"""Tampilan notifikasi pop-up SIMRS BDRS (kartu melayang di kanan atas, senada dengan tampilan web).

Fungsi utama: show(alerts)
    alerts = daftar dict: {"level": "danger" | "warning" | "info", "tag": "Suhu", "text": "...", "icon": "!"}

Cara kerja:
    1. Setiap peringatan dibuat menjadi kartu HTML (aksen merah/kuning di sisi kiri, jam WIB di bawah teks).
    2. Kartu melayang di kanan atas layar, masuk dengan animasi, lalu hilang sendiri.
       Peringatan bahaya tampil lebih lama (25 detik) daripada peringatan biasa (14 detik).
    3. Arahkan kursor ke kartu untuk menahannya agar tidak hilang.
Tidak memakai JavaScript, tidak mengubah database, dan jam diambil dari S.now() (WIB).
"""
from __future__ import annotations

from typing import Any, Sequence

import streamlit as st

import bdrs_store as S
from bdrs_ui import esc, fmt_dt

# Warna mengikuti tema aplikasi (merah-hitam), lihat TONE_COLOR di bdrs_ui.py.
LEVELS: dict[str, dict[str, Any]] = {
    "danger": {"color": "#C8102E", "soft": "#FDECEF", "label": "PERINGATAN", "life": 25, "icon": "!"},
    "warning": {"color": "#D9911A", "soft": "#FDF4E3", "label": "WASPADA", "life": 14, "icon": "!"},
    "info": {"color": "#2F6FE0", "soft": "#E9F0FC", "label": "INFO", "life": 14, "icon": "i"},
}

CSS = """
.nf-stack { position: fixed; top: 150px; right: 24px; z-index: 1000050; width: min(420px, calc(100vw - 32px));
  display: flex; flex-direction: column; gap: 12px; pointer-events: none; font-family: 'Times New Roman', Times, serif; }
.nf-card { position: relative; pointer-events: auto; display: flex; gap: 14px; align-items: flex-start;
  background: #FFFFFF; border: 1px solid #E4E4E7; border-left: 6px solid var(--nf-color); border-radius: 0.8rem;
  padding: 14px 16px 18px 14px; box-shadow: 0 14px 38px rgba(14,15,18,.22), 0 2px 6px rgba(14,15,18,.10); overflow: hidden;
  animation: nf-in .45s cubic-bezier(.2,.8,.2,1) both, nf-out .5s ease var(--nf-life) forwards; animation-delay: var(--nf-delay), calc(var(--nf-life) + var(--nf-delay)); }
.nf-card:hover, .nf-card:hover * { animation-play-state: paused; }
.nf-icon { flex: 0 0 auto; width: 38px; height: 38px; border-radius: 50%; background: var(--nf-soft); color: var(--nf-color);
  display: flex; align-items: center; justify-content: center; font-weight: 800; font-size: 20px; }
.nf-danger .nf-icon { animation: nf-pulse 1.6s ease-in-out infinite; }
.nf-tag { font-size: 11px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--nf-color); }
.nf-text { margin-top: 3px; font-size: 14.5px; font-weight: 600; line-height: 1.4; color: #0E0F12; }
.nf-time { margin-top: 6px; font-size: 12px; color: #6B7078; }
.nf-bar { position: absolute; left: 0; bottom: 0; height: 4px; width: 100%; background: var(--nf-color); opacity: .75;
  transform-origin: left; animation: nf-shrink var(--nf-life) linear var(--nf-delay) forwards; }
@keyframes nf-in { from { opacity: 0; transform: translateX(60px) scale(.96); } to { opacity: 1; transform: none; } }
@keyframes nf-out { to { opacity: 0; transform: translateX(40px); visibility: hidden; } }
@keyframes nf-shrink { from { transform: scaleX(1); } to { transform: scaleX(0); } }
@keyframes nf-pulse { 0%,100% { box-shadow: 0 0 0 0 rgba(200,16,46,.35); } 50% { box-shadow: 0 0 0 9px rgba(200,16,46,0); } }
/* Wadah markdown bawaan Streamlit tidak boleh menyisakan ruang kosong di halaman. */
div[data-testid="stElementContainer"]:has(.nf-stack) { height: 0; margin: 0; padding: 0; overflow: visible; }
@media (prefers-reduced-motion: reduce) { .nf-card, .nf-bar, .nf-icon { animation: none !important; } }
"""


def build_html(alerts: Sequence[dict[str, str]], moment: Any = None) -> str:
    """Membuat HTML kartu. Dipisah dari show() agar mudah diuji."""
    stamp = f"{fmt_dt(moment or S.now())} WIB"
    cards = []
    for index, alert in enumerate(alerts):
        level = alert.get("level", "info")
        spec = LEVELS.get(level, LEVELS["info"])
        tag = alert.get("tag") or ""
        head = f'{spec["label"]} · {tag}' if tag else spec["label"]
        style = (f'--nf-color:{spec["color"]};--nf-soft:{spec["soft"]};--nf-life:{spec["life"]}s;'
                 f'--nf-delay:{index * 0.15:.2f}s')
        cards.append(
            f'<div class="nf-card nf-{esc(level)}" role="alert" style="{style}">'
            f'<div class="nf-icon">{esc(alert.get("icon") or spec["icon"])}</div>'
            f'<div class="nf-body"><div class="nf-tag">{esc(head)}</div>'
            f'<div class="nf-text">{esc(alert.get("text", ""))}</div>'
            f'<div class="nf-time">{esc(stamp)}</div></div><div class="nf-bar"></div></div>')
    return f"<style>{CSS}</style><div class=\"nf-stack\">{''.join(cards)}</div>"


def show(alerts: Sequence[dict[str, str]]) -> None:
    """Menampilkan kartu notifikasi. Daftar kosong = tidak melakukan apa pun."""
    if alerts:
        st.markdown(build_html(alerts), unsafe_allow_html=True)
