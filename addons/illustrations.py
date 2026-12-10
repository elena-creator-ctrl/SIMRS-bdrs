"""Ilustrasi SVG buatan sendiri (tanpa file gambar dari luar).

Semua fungsi mengembalikan string HTML/SVG yang ditampilkan lewat `bdrs_ui.md`.
"""
from __future__ import annotations

from urllib.parse import quote

import bdrs_ui as U

RED = "#C8102E"
RED_DARK = "#8F0B21"
INK = "#0E0F12"


def data_uri(svg: str) -> str:
    """SVG -> data URI untuk dipakai sebagai background di CSS."""
    return "data:image/svg+xml;charset=utf-8," + quote(svg)


# --------------------------------------------------------------------------
# Ilustrasi halaman login: kantong darah, label QR, dan tetesan darah
# --------------------------------------------------------------------------
LOGIN_HERO = """<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 260 220'>
<defs><linearGradient id='b' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#E01E3C'/>
<stop offset='1' stop-color='#8F0B21'/></linearGradient></defs>
<g opacity='.18' fill='#fff'><circle cx='40' cy='40' r='3'/><circle cx='230' cy='30' r='2'/><circle cx='215' cy='190' r='3'/></g>
<path d='M118 14v22M104 36h28' stroke='#9AA0A8' stroke-width='4' stroke-linecap='round' fill='none'/>
<rect x='70' y='36' width='96' height='150' rx='18' fill='url(#b)' stroke='#FF6B80' stroke-opacity='.5' stroke-width='2'/>
<path d='M70 70h96' stroke='#fff' stroke-opacity='.35' stroke-width='2'/>
<rect x='88' y='92' width='60' height='60' rx='6' fill='#fff'/>
<g fill='#0E0F12'><rect x='94' y='98' width='14' height='14'/><rect x='128' y='98' width='14' height='14'/>
<rect x='94' y='132' width='14' height='14'/><rect x='114' y='116' width='6' height='6'/><rect x='124' y='126' width='8' height='8'/>
<rect x='134' y='136' width='8' height='10'/><rect x='114' y='136' width='6' height='10'/></g>
<path d='M118 186v18' stroke='#9AA0A8' stroke-width='4' stroke-linecap='round'/>
<path d='M204 70c10 14 18 24 18 34a18 18 0 0 1-36 0c0-10 8-20 18-34z' fill='#FF4D67'/>
<path d='M40 120c7 10 12 17 12 24a12 12 0 0 1-24 0c0-7 5-14 12-24z' fill='#FF4D67' opacity='.75'/>
</svg>"""


def _drop(size: int = 22, color: str = RED) -> str:
    return (f"<svg width='{size}' height='{size}' viewBox='0 0 24 24' aria-hidden='true'>"
            f"<path d='M12 2c5 7 8 11 8 14.5A8 8 0 0 1 4 16.5C4 13 7 9 12 2z' fill='{color}'/></svg>")


def blood_badge(group: str, size: int = 42) -> str:
    """Lencana tetesan darah berisi golongan, mis. A+ atau O-."""
    label = U.esc(group.replace("-", "−"))
    return (f"<svg class='ax-drop' width='{size}' height='{size}' viewBox='0 0 40 40' role='img' aria-label='Golongan {label}'>"
            "<path d='M20 3c8 11 13 17 13 23a13 13 0 0 1-26 0c0-6 5-12 13-23z' fill='url(#axg)'/>"
            "<defs><linearGradient id='axg' x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#E01E3C'/>"
            "<stop offset='1' stop-color='#8F0B21'/></linearGradient></defs>"
            f"<text x='20' y='31' text-anchor='middle' font-size='11' font-weight='800' fill='#fff' "
            f"font-family='Times New Roman,Times,serif'>{label}</text></svg>")


def empty(text: str, hint: str = "") -> str:
    """Kotak kosong dengan ilustrasi kecil untuk kondisi 'belum ada data'."""
    art = ("<svg width='96' height='72' viewBox='0 0 96 72' aria-hidden='true'>"
           "<rect x='14' y='22' width='68' height='42' rx='8' fill='#F4F4F6' stroke='#D6D9DE' stroke-width='2'/>"
           "<path d='M14 34h68' stroke='#D6D9DE' stroke-width='2'/>"
           "<path d='M48 4c5 7 8 11 8 14.5a8 8 0 0 1-16 0C40 15 43 11 48 4z' fill='#C8102E' opacity='.85'/>"
           "<circle cx='36' cy='48' r='3' fill='#C4C7CD'/><circle cx='60' cy='48' r='3' fill='#C4C7CD'/>"
           "<path d='M40 56q8-5 16 0' stroke='#C4C7CD' stroke-width='2' fill='none' stroke-linecap='round'/></svg>")
    hint_html = f"<div class='ax-empty-hint'>{U.esc(hint)}</div>" if hint else ""
    return f"<div class='ax-empty'>{art}<div class='ax-empty-text'>{U.esc(text)}</div>{hint_html}</div>"


ROLE_ART = {
    # ikon sederhana per role: (warna, path)
    "Admin": ("#363B44", "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"),
    "Kepala Bank Darah": ("#8F0B21", "M5 19h14M7 19V9l5-4 5 4v10M10 19v-5h4v5"),
    "Petugas BDRS": ("#C8102E", "M12 3c5 7 8 11 8 14.5A8 8 0 0 1 4 16.5C4 13 7 9 12 3z"),
    "Dokter": ("#1D4FB8", "M6 4v6a6 6 0 0 0 12 0V4M12 16v2a3 3 0 0 0 6 0v-1"),
    "Perawat": ("#16643A", "M10 4h4v6h6v4h-6v6h-4v-6H4v-4h6z"),
    "Unit Layanan": ("#5B2DB3", "M4 20V8l8-4 8 4v12M9 20v-6h6v6"),
    "UTD PMI": ("#974806", "M3 16h11V6H3zM14 10h4l3 3v3h-7M7 19a2 2 0 1 0 0-.1M17 19a2 2 0 1 0 0-.1"),
}


def greeting(full_name: str, role: str, line: str) -> str:
    """Kartu sapaan dengan ikon sesuai role."""
    color, path = ROLE_ART.get(role, ("#5C616A", "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 20a8 8 0 0 1 16 0"))
    icon = (f"<svg width='34' height='34' viewBox='0 0 24 24' aria-hidden='true'><path d='{path}' fill='none' "
            f"stroke='{color}' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>")
    first = U.esc(full_name.split(",")[0])
    return (f"<div class='ax-greet' style='--rc:{color}'><div class='ax-greet-ic'>{icon}</div>"
            f"<div><div class='ax-greet-hi'>Halo, {first}</div><div class='ax-greet-sub'>{U.esc(role)} · {U.esc(line)}</div>"
            f"</div></div>")


def drop_icon(size: int = 18) -> str:
    return _drop(size)
