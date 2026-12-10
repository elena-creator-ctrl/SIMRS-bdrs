"""Fitur tambahan: tombol tetesan darah di halaman Perkiraan stok -> langsung ke menu Pasokan UTD.

Tombolnya melayang di sisi kanan layar. Bentuk dan wajahnya mengikuti tetesan darah di halaman login.
Modul ini hanya menampilkan tombol dan berpindah halaman; tidak membaca atau mengubah data apa pun.
"""
from __future__ import annotations

from urllib.parse import quote

import streamlit as st

import bdrs_ui as U

PAGE_KEY = "pasokan"           # kunci halaman tujuan di daftar menu (simrs.py)
BUTTON_KEY = "fc_drop_btn"     # nama kunci tombol; dipakai juga oleh CSS di bawah

# Langkah 1: gambar tetesan (SVG) dengan badan merah, kilau, pipi, mata, dan senyum.
DROP_SVG = (
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 60 68'>"
    "<defs><radialGradient id='b' cx='.35' cy='.3' r='.9'>"
    "<stop offset='0' stop-color='#FF7C8E'/><stop offset='.42' stop-color='#EC2445'/>"
    "<stop offset='.8' stop-color='#C20F31'/><stop offset='1' stop-color='#900823'/></radialGradient></defs>"
    "<path d='M30 2C25 12 9 26 9 43C9 56 18 64 30 64C42 64 51 56 51 43C51 26 35 12 30 2Z' fill='url(#b)'/>"
    "<ellipse cx='20' cy='29' rx='3.6' ry='8' fill='#fff' opacity='.55' transform='rotate(28 20 29)'/>"
    "<circle cx='25' cy='18' r='1.6' fill='#fff' opacity='.7'/>"
    "<ellipse cx='18' cy='49' rx='3.4' ry='2' fill='#FF9AAA' opacity='.6'/>"
    "<ellipse cx='42' cy='49' rx='3.4' ry='2' fill='#FF9AAA' opacity='.6'/>"
    "<ellipse cx='23' cy='40' rx='5' ry='5.8' fill='#fff'/><circle cx='23' cy='40.6' r='3' fill='#16080B'/>"
    "<circle cx='21.8' cy='39.2' r='1.1' fill='#fff'/>"
    "<ellipse cx='37' cy='40' rx='5' ry='5.8' fill='#fff'/><circle cx='37' cy='40.6' r='3' fill='#16080B'/>"
    "<circle cx='35.8' cy='39.2' r='1.1' fill='#fff'/>"
    "<path d='M26 48.5q4 4 8 0' stroke='#5E0716' stroke-width='1.6' stroke-linecap='round' fill='none'/>"
    "</svg>"
)
DROP_URI = "data:image/svg+xml," + quote(DROP_SVG)   # supaya aman dipakai sebagai background CSS

# Langkah 2: gaya tombol. Teks tombol disembunyikan secara visual (tetap terbaca oleh pembaca layar).
CSS = f"""
<div class="fcd-css"></div>
<style>
div[data-testid="stElementContainer"]:has(.fcd-css) {{ height: 0; margin: 0; }}
.st-key-{BUTTON_KEY} {{ position: fixed; right: 14px; bottom: 120px; z-index: 100; width: 68px !important; }}
.st-key-{BUTTON_KEY} button {{
  position: relative; width: 68px; height: 78px; min-height: 0; padding: 0; border: 0; border-radius: 0;
  background: url("{DROP_URI}") center / contain no-repeat transparent; box-shadow: none;
  filter: drop-shadow(0 4px 6px rgba(150, 10, 35, .35)); animation: fcdBob 2.4s ease-in-out infinite;
  transition: transform .2s ease, filter .2s ease; }}
.st-key-{BUTTON_KEY} button p, .st-key-{BUTTON_KEY} button div {{ font-size: 0; color: transparent; }}
.st-key-{BUTTON_KEY} button:hover, .st-key-{BUTTON_KEY} button:focus-visible {{
  background-color: transparent; transform: scale(1.12) rotate(-4deg);
  filter: drop-shadow(0 6px 9px rgba(150, 10, 35, .5)); animation-play-state: paused; }}
.st-key-{BUTTON_KEY} button:active {{ transform: scale(.96); }}
.st-key-{BUTTON_KEY} button::after {{
  content: "Pasokan UTD"; position: absolute; left: 50%; top: 100%; transform: translateX(-50%); margin-top: 2px;
  padding: 2px 8px; border-radius: 999px; background: #0E0F12; color: #fff; font-size: 10.5px; font-weight: 700;
  white-space: nowrap; letter-spacing: .02em; }}
@keyframes fcdBob {{ 0%, 100% {{ transform: translateY(0); }} 50% {{ transform: translateY(-5px); }} }}
@media (max-width: 900px) {{ .st-key-{BUTTON_KEY} {{ right: 6px; bottom: 90px; zoom: .8; }} }}
@media (prefers-reduced-motion: reduce) {{ .st-key-{BUTTON_KEY} button {{ animation: none; }} }}
</style>
"""


def show_button() -> None:
    """Menampilkan tombol tetesan. Hanya tampil bila menu Pasokan UTD boleh dibuka oleh pengguna ini."""
    # Langkah 3: peran yang tidak punya menu Pasokan UTD tidak melihat tombolnya.
    if not U.has_page(PAGE_KEY):
        return
    st.markdown(CSS, unsafe_allow_html=True)
    # Langkah 4: klik -> pindah ke halaman Pasokan UTD.
    if st.button("Pasokan UTD", key=BUTTON_KEY, help="Buka menu Pasokan UTD"):
        U.go(PAGE_KEY)
