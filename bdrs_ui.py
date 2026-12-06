"""Komponen tampilan bersama untuk SIMRS BDRS (tema hitam-merah: aksen merah darah, panel putih, sidebar hitam)."""
from __future__ import annotations

import hashlib
import html
from datetime import date, datetime
from typing import Any, Callable, Sequence

import pandas as pd
import streamlit as st

import bdrs_store as S

# Diisi simrs.py setiap run: kunci halaman -> st.Page
PAGES: dict[str, Any] = {}

BRAND = "#C8102E"
BRAND_DARK = "#8F0B21"
INK = "#0E0F12"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

# Palet hitam-merah:
#   merah utama #C8102E · merah gelap #8F0B21 · hitam #0E0F12 · abu latar #F4F4F6 · garis #E4E4E7
CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, .stApp, .stMarkdown, button, input, textarea, select { font-family: 'Inter', system-ui, sans-serif; }
.stApp { background: #F4F4F6; }
.block-container { padding-top: 1.4rem; padding-bottom: 3rem; max-width: 1440px; }
h1, h2, h3 { letter-spacing: -0.015em; color: #0E0F12; }
::selection { background: rgba(200,16,46,.18); }
[data-testid="stHeader"] { background: transparent; }
/* Garis aksen merah-hitam di tepi atas layar */
.stApp::before { content:""; position:fixed; top:0; left:0; right:0; height:3px; z-index:999991;
  background: linear-gradient(90deg, #0E0F12 0%, #C8102E 45%, #8F0B21 100%); }

/* ---------------- Sidebar hitam ---------------- */
[data-testid="stSidebar"] { background: linear-gradient(180deg, #0B0C0F 0%, #111216 65%, #1B0A0E 100%);
  border-right: 1px solid #1F2126; }
[data-testid="stSidebar"] * { color: #C9CCD2; }
[data-testid="stSidebarNavSeparator"] { border-color: #23262C; }
[data-testid="stNavSectionHeader"] { color: #6E737C !important; font-size: .68rem !important; letter-spacing: .1em;
  text-transform: uppercase; font-weight: 700 !important; margin-top: .4rem; }
[data-testid="stSidebarNav"] a { border-radius: 8px; margin: 1px 0; transition: background .15s ease; }
[data-testid="stSidebarNav"] a:hover { background: #1A1B20; }
[data-testid="stSidebarNav"] a[aria-current="page"] {
  background: linear-gradient(90deg, rgba(200,16,46,.32) 0%, rgba(200,16,46,.06) 100%);
  box-shadow: inset 3px 0 0 #E11D3F; }
[data-testid="stSidebarNav"] a[aria-current="page"] span { color: #fff !important; font-weight: 600; }
[data-testid="stSidebarNav"] a[aria-current="page"] [data-testid="stIconMaterial"] { color: #FF4D67 !important; }
.brand { display:flex; align-items:center; gap:.65rem; padding:.2rem 0 .6rem 0; }
.brand-mark { width:38px; height:38px; border-radius:10px; background: linear-gradient(145deg,#E01E3C,#8F0B21);
  display:flex; align-items:center; justify-content:center; color:#fff !important; font-weight:800; font-size:.95rem;
  box-shadow: 0 6px 18px rgba(200,16,46,.35); }
.brand-name { font-weight:800; color:#fff !important; line-height:1.1; letter-spacing:-.01em; }
.brand-sub { font-size:.72rem; color:#8B919A !important; }
.side-user { background:#16171B; border:1px solid #24272D; border-radius:10px; padding:.65rem .75rem;
  margin-top:.6rem; font-size:.78rem; line-height:1.45; }
.side-user b { color:#fff !important; font-size:.84rem; }

/* ---------------- Bar atas (header) ---------------- */
div.st-key-topbar { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:.4rem .5rem;
  box-shadow: 0 1px 2px rgba(14,15,18,.05); margin-bottom:.6rem; }

/* ---------------- Tombol ---------------- */
button[kind="primary"], button[kind="primaryFormSubmit"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(180deg, #D3163A 0%, #B0102A 100%) !important; border: 1px solid #9E0E26 !important;
  color: #fff !important; font-weight: 600 !important;
  box-shadow: 0 1px 2px rgba(14,15,18,.18), inset 0 1px 0 rgba(255,255,255,.14); transition: all .15s ease; }
button[kind="primary"]:hover, button[kind="primaryFormSubmit"]:hover,
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background: linear-gradient(180deg, #B8122F 0%, #8F0B21 100%) !important; box-shadow: 0 4px 12px rgba(200,16,46,.28); }
button[kind="secondary"], button[kind="secondaryFormSubmit"] { border-color:#D9DADF; font-weight:500;
  transition: all .15s ease; }
button[kind="secondary"]:hover, button[kind="secondaryFormSubmit"]:hover { border-color:#C8102E; color:#C8102E; }

/* ---------------- Input, tab, expander, tabel ---------------- */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { border-radius: 8px !important; }
[data-baseweb="tab-list"] { gap: .35rem; border-bottom: 1px solid #E4E4E7; }
[data-baseweb="tab"] { font-weight: 600; color: #5B6068; }
[data-baseweb="tab"][aria-selected="true"] { color: #C8102E; }
[data-testid="stExpander"] details { border-radius: 10px; background: #fff; border-color: #E4E4E7; }
[data-testid="stExpander"] summary:hover { color: #C8102E; }
[data-testid="stDataFrame"] { border-radius: 10px; overflow: hidden; }

/* ---------------- Panel putih ---------------- */
div[class*="st-key-panel_"] { background:#fff; border-radius:12px !important; border:1px solid #E4E4E7 !important;
  box-shadow: 0 1px 2px rgba(14,15,18,.04), 0 4px 14px rgba(14,15,18,.03); }
.sec-head { border-bottom:1px solid #EFEFF2; padding-bottom:.55rem; margin-bottom:.35rem; }
.stMarkdown .sec-title, .sec-title { font-weight:700; font-size:.98rem !important; color:#0E0F12; margin:0 0 .1rem 0; display:flex; align-items:center; gap:.5rem; }
.sec-title:before { content:""; width:8px; height:8px; border-radius:2px; background:#C8102E; flex-shrink:0; }
.stMarkdown .sec-cap, .sec-cap { font-size:.8rem !important; color:#6B7079; margin:0; }

/* ---------------- Judul halaman ---------------- */
.page-head { border-left:4px solid #C8102E; padding:.1rem 0 .1rem .85rem; margin:.2rem 0 1rem 0; }
.stMarkdown .page-title, .page-title { font-size:1.6rem !important; font-weight:800; color:#0E0F12; margin:0; line-height:1.2; letter-spacing:-.02em; }
.stMarkdown .page-sub, .page-sub { color:#6B7079; font-size:.88rem !important; margin:.2rem 0 0 0; }
.crumb { font-size:.7rem; color:#C8102E; text-transform:uppercase; letter-spacing:.1em; font-weight:700; }

/* ---------------- KPI ---------------- */
.kpi { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:14px 16px; height:100%; min-height:150px;
  box-shadow: 0 1px 2px rgba(14,15,18,.04); position:relative; overflow:hidden; transition: all .15s ease; }
.kpi:hover { border-color:#C8102E; box-shadow: 0 6px 18px rgba(14,15,18,.07); transform: translateY(-1px); }
.kpi-label { font-size:.72rem; color:#6B7079; font-weight:700; text-transform:uppercase; letter-spacing:.06em;
  display:flex; align-items:center; gap:.45rem; }
.kpi-label:before { content:""; width:8px; height:8px; border-radius:50%; background:var(--tone,#9AA0A8); flex-shrink:0; }
.kpi-value { font-size:2rem; font-weight:800; color:#0E0F12; line-height:1.15; margin-top:.3rem;
  font-variant-numeric: tabular-nums; letter-spacing:-.02em; }
.kpi-sub { font-size:.78rem; color:#6B7079; margin-top:.15rem; }
/* KPI utama: kartu hitam dengan aksen merah */
.kpi.kpi-dark { background: radial-gradient(circle at 100% 0%, rgba(200,16,46,.55) 0%, rgba(200,16,46,0) 55%),
  linear-gradient(160deg, #15161A 0%, #0B0C0F 100%); border-color:#0B0C0F; }
.kpi.kpi-dark .kpi-label { color:#B9BDC4; } .kpi.kpi-dark .kpi-label:before { background:#FF4D67; }
.kpi.kpi-dark .kpi-value { color:#fff; } .kpi.kpi-dark .kpi-sub { color:#9DA2AA; }

/* ---------------- Tile golongan darah ---------------- */
.grp-grid { display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap:10px; }
.grp { border:1px solid #E4E4E7; border-radius:12px; padding:10px 12px; background:#fff; transition: border-color .15s ease; }
.grp:hover { border-color:#C8102E; }
.grp-name { font-size:1.35rem; font-weight:800; color:#C8102E; letter-spacing:-.02em; }
.grp-count { font-size:1.5rem; font-weight:800; color:#0E0F12; float:right; font-variant-numeric: tabular-nums; }
.grp-foot { font-size:.72rem; color:#6B7079; clear:both; margin-top:.2rem; }
.grp.low { background:#FFF8EB; border-color:#F2C46F; }
.grp.out { background:#FDEBEE; border-color:#EFA0AD; }

/* ---------------- Chip status ---------------- */
.chip { display:inline-block; padding:2px 9px; border-radius:6px; font-size:.72rem; font-weight:600;
  border:1px solid transparent; white-space:nowrap; letter-spacing:.01em; }
.t-green { background:#E9F6EF; color:#16643A; border-color:#C3E6D1; }
.t-amber { background:#FFF5DE; color:#875200; border-color:#F3D594; }
.t-red { background:#FDEBEE; color:#A00D27; border-color:#F2B5C0; }
.t-blue { background:#EAF1FD; color:#1D4FB8; border-color:#C3D4F5; }
.t-violet { background:#F2ECFD; color:#5B2DB3; border-color:#D8CAF5; }
.t-indigo { background:#ECEDFB; color:#3730A3; border-color:#CBCEF2; }
.t-orange { background:#FFEFE2; color:#974806; border-color:#F5CFAB; }
.t-slate { background:#EEEFF2; color:#363B44; border-color:#D6D9DE; }
.t-gray { background:#F3F3F5; color:#5C616A; border-color:#E0E1E5; }
.t-dark { background:#0E0F12; color:#fff; }

/* ---------------- Kartu kantong ---------------- */
.ucard { display:flex; gap:14px; align-items:center; }
.ugrp { width:64px; height:64px; border-radius:14px; background: linear-gradient(145deg,#D3163A,#8F0B21); color:#fff;
  display:flex; flex-direction:column; align-items:center; justify-content:center; font-weight:800; font-size:1.3rem;
  flex-shrink:0; box-shadow: 0 6px 16px rgba(200,16,46,.28); }
.ugrp small { font-size:.62rem; font-weight:600; opacity:.85; }
.uid { font-weight:800; font-size:1.05rem; color:#0E0F12; }
.umeta { font-size:.8rem; color:#5C616A; margin-top:.15rem; }
.kv { display:grid; grid-template-columns: 160px 1fr; gap:4px 12px; font-size:.84rem; margin-top:.4rem; }
.kv div:nth-child(odd) { color:#6B7079; }
.kv div:nth-child(even) { color:#0E0F12; font-weight:500; }

/* ---------------- Timeline ---------------- */
.tl { position:relative; margin-left:8px; padding-left:20px; border-left:2px solid #E4E4E7; }
.tl-item { position:relative; padding:0 0 14px 0; }
.tl-dot { position:absolute; left:-27px; top:3px; width:12px; height:12px; border-radius:50%; background:#fff;
  border:3px solid #C8102E; }
.tl-dot.muted { border-color:#9AA0A8; }
.tl-time { font-size:.74rem; color:#6B7079; }
.tl-act { font-weight:700; color:#0E0F12; font-size:.9rem; }
.tl-who { font-size:.8rem; color:#363B44; }
.tl-note { font-size:.78rem; color:#6B7079; margin-top:.1rem; }

/* ---------------- Stepper: selesai = hitam, aktif = merah ---------------- */
.steps { display:flex; gap:0; margin:.5rem 0 .7rem 0; }
.step { flex:1; text-align:center; position:relative; font-size:.74rem; color:#9AA0A8; font-weight:600; }
.step:before { content:""; position:absolute; top:11px; left:-50%; width:100%; height:3px; background:#E4E4E7; z-index:0; }
.step:first-child:before { display:none; }
.step .dot { width:24px; height:24px; border-radius:50%; background:#E4E4E7; color:#fff; margin:0 auto 4px auto;
  position:relative; z-index:1; display:flex; align-items:center; justify-content:center; font-size:.7rem; }
.step.done { color:#0E0F12; } .step.done .dot { background:#0E0F12; } .step.done:before { background:#0E0F12; }
.step.cur { color:#C8102E; } .step.cur .dot { background:#C8102E; box-shadow:0 0 0 4px rgba(200,16,46,.18); }
.step.cur:before { background:#0E0F12; }
.step.bad { color:#8F0B21; } .step.bad .dot { background:#8F0B21; }

/* ---------------- Daftar ringkas ---------------- */
.li { display:flex; justify-content:space-between; gap:10px; padding:8px 0; border-bottom:1px solid #F0F0F3; font-size:.84rem; }
.li:last-child { border-bottom:none; }
.li-main { color:#0E0F12; font-weight:600; } .li-sub { color:#6B7079; font-size:.76rem; }
.bar { height:8px; border-radius:6px; background:#F0F0F3; overflow:hidden; margin-top:4px; }
.bar > span { display:block; height:100%; background: linear-gradient(90deg,#8F0B21,#C8102E); border-radius:6px; }
.notif { padding:8px 0; border-bottom:1px solid #F0F0F3; }
.notif.unread .li-main:before { content:"● "; color:#C8102E; }

/* ---------------- Banner ---------------- */
.banner { border-radius:10px; padding:10px 14px; font-size:.86rem; margin:.2rem 0 .6rem 0; border-left-width:4px !important; }
.banner.red { background:#FDEBEE; color:#7A0A1D; border:1px solid #F2B5C0; border-left-color:#C8102E !important; }
.banner.amber { background:#FFF5DE; color:#6B4100; border:1px solid #F3D594; border-left-color:#D9911A !important; }
.banner.green { background:#E9F6EF; color:#13573A; border:1px solid #C3E6D1; border-left-color:#1F8A4C !important; }
.banner.blue { background:#EAF1FD; color:#163F94; border:1px solid #C3D4F5; border-left-color:#2F6FE0 !important; }

/* ---------------- Label QR ---------------- */
.qr-grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(190px,1fr)); gap:10px; }
.qr-label { border:1px dashed #C4C7CD; border-radius:10px; padding:10px; background:#fff; text-align:center; }
.qr-label img { width:120px; height:120px; image-rendering: pixelated; }
.qr-id { font-weight:800; font-size:.86rem; color:#0E0F12; }
.qr-meta { font-size:.72rem; color:#5C616A; }

/* ---------------- Halaman login ---------------- */
.login-hero { background: radial-gradient(circle at 90% 8%, rgba(200,16,46,.55) 0%, rgba(200,16,46,0) 42%),
  radial-gradient(circle at 0% 100%, rgba(143,11,33,.45) 0%, rgba(143,11,33,0) 45%),
  linear-gradient(160deg, #0B0C0F 0%, #131418 55%, #1E0A0F 100%);
  border-radius:18px; padding:36px 34px; color:#fff; min-height:560px; border:1px solid #1F2126;
  box-shadow: 0 20px 40px rgba(14,15,18,.18); }
.login-hero h1 { color:#fff; font-size:2.05rem; font-weight:800; margin:1rem 0 .5rem 0; line-height:1.15; letter-spacing:-.02em; }
.login-hero p { color:#B9BDC4; font-size:.92rem; line-height:1.6; }
.login-hero ul { list-style:none; padding-left:0; margin-top:1rem; }
.login-hero li { color:#E6E8EC; font-size:.88rem; margin:.5rem 0; display:flex; gap:.6rem; align-items:flex-start; }
.login-hero li:before { content:"✓"; color:#FF4D67; font-weight:800; }
div.st-key-login_card { background:#fff; border:1px solid #E4E4E7; border-radius:16px; padding:1.6rem 1.6rem 1rem 1.6rem;
  box-shadow: 0 10px 30px rgba(14,15,18,.06); }
.dummy-chip { display:inline-block; background:rgba(200,16,46,.07); color:#A00D27; border:1px solid rgba(200,16,46,.28);
  border-radius:6px; padding:3px 10px; font-size:.7rem; font-weight:700; letter-spacing:.06em; }
.login-hero .dummy-chip { background:rgba(255,255,255,.07); color:#FFC2CC; border-color:rgba(255,255,255,.18); }
"""

STATUS_TONE: dict[str, str] = {
    S.KARANTINA: "amber", S.TERSEDIA: "green", S.CROSSMATCH: "blue", S.SIAP: "violet", S.DIKELUARKAN: "indigo",
    S.DITRANSFUSIKAN: "slate", S.DIKEMBALIKAN: "orange", S.TIDAK_LAYAK: "red", S.DIBLOKIR: "red",
    S.DIMUSNAHKAN: "gray", S.DIRETUR: "gray",
    S.REQ_MENUNGGU: "amber", S.REQ_DISETUJUI: "blue", S.REQ_SIAP: "violet", S.REQ_SELESAI: "green",
    S.REQ_DITOLAK: "red", S.REQ_DIBATALKAN: "gray",
    S.SAMPLE_BELUM: "gray", S.SAMPLE_DIKIRIM: "blue", S.SAMPLE_DITERIMA: "green", S.SAMPLE_ULANG: "red",
    S.SAMPLE_DISCREPANCY: "red", "Discrepancy": "red",
    "CITO": "red", "Biasa": "gray",
    "Menunggu UTD": "amber", "Diproses UTD": "blue", "Dikirim": "blue", "Ditolak UTD": "red",
    "Dalam pengiriman": "blue", "Diterima sebagian": "amber",
    "Menunggu persetujuan": "amber", "Menunggu persetujuan UTD": "amber", "Disetujui UTD": "green",
    "Dilaporkan": "red", "Investigasi selesai": "green",
    "Kompatibel": "green", "Inkompatibel": "red", "Dalam proses": "blue", "Dibatalkan (recall)": "gray",
    "Berjalan": "blue", "Dihentikan (reaksi)": "red",
    "Aman": "green", "Menipis": "amber", "Habis": "red", "Ringan": "amber", "Sedang": "orange", "Berat": "red",
}


# --------------------------------------------------------------------------
# Format
# --------------------------------------------------------------------------
def esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def fmt_date(value: Any) -> str:
    if not value:
        return "-"
    d = value if isinstance(value, date) else date.fromisoformat(str(value)[:10])
    return f"{d.day:02d} {MONTHS[d.month - 1]} {d.year}"


def fmt_dt(value: Any) -> str:
    if not value:
        return "-"
    moment = value if isinstance(value, datetime) else S.parse_ts(str(value))
    return f"{moment.day:02d} {MONTHS[moment.month - 1]} {moment.year} {moment:%H.%M}"


def fmt_time(value: Any) -> str:
    if not value:
        return "-"
    moment = S.parse_ts(str(value))
    if moment.date() == S.today():
        return f"Hari ini {moment:%H.%M}"
    return fmt_dt(moment)


def days_text(expiry: Any) -> str:
    left = S.days_left(expiry)
    if left < 0:
        return f"kedaluwarsa {-left} hari lalu"
    if left == 0:
        return "kedaluwarsa hari ini"
    return f"{left} hari lagi"


def chip(text: Any, tone: str | None = None) -> str:
    tone = tone or STATUS_TONE.get(str(text), "gray")
    return f'<span class="chip t-{tone}">{esc(text)}</span>'


def md(content: str) -> None:
    st.markdown(content, unsafe_allow_html=True)


def inject_css() -> None:
    md(f"<style>{CSS}</style>")


# --------------------------------------------------------------------------
# Tata letak
# --------------------------------------------------------------------------
def page_title(title: str, subtitle: str = "", crumb: str = "") -> None:
    crumb_html = f'<div class="crumb">{esc(crumb)}</div>' if crumb else ""
    sub_html = f'<p class="page-sub">{esc(subtitle)}</p>' if subtitle else ""
    md(f'<div class="page-head">{crumb_html}<p class="page-title">{esc(title)}</p>{sub_html}</div>')


def panel(key: str, title: str = "", caption: str = ""):
    container = st.container(border=True, key=f"panel_{key}")
    if title or caption:
        with container:
            md('<div class="sec-head">'
               + (f'<p class="sec-title">{esc(title)}</p>' if title else "")
               + (f'<p class="sec-cap">{esc(caption)}</p>' if caption else "")
               + "</div>")
    return container


TONE_COLOR = {"red": "#C8102E", "green": "#1F8A4C", "amber": "#D9911A", "blue": "#2F6FE0", "violet": "#6D3FD1",
              "gray": "#9AA0A8", "orange": "#E06A10", "dark": "#0E0F12"}


def kpi(label: str, value: Any, sub: str = "", tone: str = "gray") -> str:
    css = "kpi kpi-dark" if tone == "dark" else "kpi"  # tone "dark" = kartu KPI utama berwarna hitam
    return (f'<div class="{css}" style="--tone:{TONE_COLOR.get(tone, "#9AA0A8")}"><div class="kpi-label">{esc(label)}</div>'
            f'<div class="kpi-value">{esc(value)}</div><div class="kpi-sub">{esc(sub)}</div></div>')


def kpi_row(items: Sequence[tuple[str, Any, str, str]]) -> None:
    columns = st.columns(len(items))
    for column, (label, value, sub, tone) in zip(columns, items):
        with column:
            md(kpi(label, value, sub, tone))


def banner(text: str, tone: str = "blue") -> None:
    md(f'<div class="banner {tone}">{text}</div>')


def stepper(steps: Sequence[tuple[str, str]]) -> None:
    """steps: (label, state) dengan state done / cur / todo / bad."""
    parts = []
    for index, (label, state) in enumerate(steps, start=1):
        mark = "✓" if state == "done" else ("!" if state == "bad" else str(index))
        parts.append(f'<div class="step {state}"><div class="dot">{mark}</div>{esc(label)}</div>')
    md(f'<div class="steps">{"".join(parts)}</div>')


def kv(pairs: Sequence[tuple[str, Any]]) -> None:
    md('<div class="kv">' + "".join(f"<div>{esc(k)}</div><div>{v}</div>" for k, v in pairs) + "</div>")


# --------------------------------------------------------------------------
# Aksi & pesan
# --------------------------------------------------------------------------
def act(fn: Callable[[], Any], success: str | Callable[[Any], str] | None = None) -> tuple[bool, Any]:
    """Menjalankan aksi backend; pesan WorkflowError ditampilkan, pesan sukses ditampilkan setelah rerun."""
    try:
        result = fn()
    except S.WorkflowError as exc:
        st.error(str(exc))
        return False, None
    if success:
        st.session_state["_flash"] = success(result) if callable(success) else success
    return True, result


def show_flash() -> None:
    message = st.session_state.pop("_flash", None)
    if message:
        st.toast(message, icon=":material/check_circle:")


def go(key: str) -> None:
    page = PAGES.get(key)
    if page is not None:
        st.switch_page(page)


def has_page(key: str) -> bool:
    return key in PAGES


def user() -> dict[str, Any]:
    return st.session_state["user"]


def ward_unit(actor: dict) -> str | None:
    return actor["service_unit"] if actor["role"] in S.WARD_ROLES else None


# --------------------------------------------------------------------------
# Tabel
# --------------------------------------------------------------------------
def table(rows: Sequence[dict[str, Any]], columns: dict[str, str], *, key: str | None = None, select: bool = False,
          height: int | None = None, empty: str = "Belum ada data.", column_config: dict | None = None,
          formatters: dict[str, Callable[[Any], Any]] | None = None) -> dict[str, Any] | None:
    """Menampilkan tabel; bila select=True mengembalikan baris yang dipilih."""
    if not rows:
        st.caption(empty)
        return None
    formatters = formatters or {}
    frame = pd.DataFrame([
        {label: formatters[source](row.get(source)) if source in formatters else row.get(source)
         for source, label in columns.items()}
        for row in rows
    ])
    kwargs: dict[str, Any] = {"hide_index": True, "column_config": column_config}
    if height:
        kwargs["height"] = height
    if select:
        # Streamlit mengingat pilihan sebagai nomor baris. Bila isi daftar berubah (mis. kantong baru saja
        # dikeluarkan), nomor lama bisa menunjuk baris lain atau di luar daftar. Kunci tabel diikat ke isi
        # kolom pertama sehingga pilihan otomatis direset setiap kali daftar berubah.
        first = next(iter(columns))
        digest = hashlib.md5("|".join(str(row.get(first)) for row in rows).encode("utf-8")).hexdigest()[:10]
        event = st.dataframe(frame, key=f"{key}_{digest}" if key else None, on_select="rerun",
                             selection_mode="single-row", **kwargs)
        chosen = event.selection.rows
        return rows[chosen[0]] if chosen and chosen[0] < len(rows) else None
    st.dataframe(frame, key=key, **kwargs)
    return None


# --------------------------------------------------------------------------
# Kantong darah
# --------------------------------------------------------------------------
def issue_block_reason(unit: dict[str, Any]) -> str | None:
    """Alasan kantong tidak boleh dikeluarkan (None = boleh)."""
    if unit["recall_flag"]:
        return "Kantong terkena recall dari UTD — diblokir."
    if S.is_expired(unit) and unit["status"] not in S.FINAL_STATUSES:
        return "Kantong sudah kedaluwarsa — otomatis diblokir dari distribusi."
    if unit["status"] == S.KARANTINA:
        return "Kantong masih Karantina — wajib lolos pemeriksaan sebelum bisa dipakai."
    if unit["status"] == S.TERSEDIA:
        return "Belum ada crossmatch kompatibel — kantong belum dialokasikan untuk pasien."
    if unit["status"] != S.SIAP:
        return f"Status {unit['status']} tidak bisa dikeluarkan."
    return None


def unit_card(unit: dict[str, Any], show_flags: bool = True) -> None:
    flags = []
    if show_flags:
        if unit["recall_flag"]:
            flags.append(chip("Recall", "red"))
        if unit["status"] not in S.FINAL_STATUSES and S.is_expired(unit):
            flags.append(chip("Kedaluwarsa", "red"))
        elif unit["status"] in S.IN_STORAGE_STATUSES and S.days_left(unit["expiry_date"]) <= S.get_settings()["near_expiry_days"]:
            flags.append(chip("Mendekati kedaluwarsa", "amber"))
    md(
        f'<div class="ucard"><div class="ugrp">{esc(unit["abo"])}{esc(unit["rhesus"])}<small>{esc(unit["component"])}</small></div>'
        f'<div><div class="uid">{esc(unit["unit_id"])} &nbsp;{chip(unit["status"])} {" ".join(flags)}</div>'
        f'<div class="umeta">No. kantong {esc(unit["bag_number"])} · {esc(S.COMPONENTS.get(unit["component"], unit["component"]))}'
        f' · {esc(unit["volume_ml"])} mL</div>'
        f'<div class="umeta">Kedaluwarsa {fmt_date(unit["expiry_date"])} ({days_text(unit["expiry_date"])}) · {esc(unit["location"])}</div>'
        f"</div></div>"
    )


def unit_details(unit: dict[str, Any]) -> None:
    kv([
        ("Sumber", esc(unit["supplier"])),
        ("Kode donor", esc(unit["donor_code"] or "-")),
        ("Tanggal pengambilan", fmt_date(unit["collection_date"])),
        ("Diterima", f'{fmt_dt(unit["received_at"])} oleh {esc(unit["received_by"])}'),
        ("Umur simpan terpakai", f'{S.shelf_life_used_pct(unit)}%'),
        ("Suhu saat terima", f'{unit["temperature"]} °C' if unit["temperature"] is not None else "-"),
        ("Manifest", esc(unit["manifest_id"] or "-")),
        ("Dialokasikan untuk", esc(unit["allocated_request_id"] or "-")),
    ])


def timeline(events: Sequence[dict[str, Any]], newest_first: bool = True) -> None:
    if not events:
        st.caption("Belum ada riwayat.")
        return
    items = list(reversed(events)) if newest_first else list(events)
    parts = []
    for event in items:
        change = ""
        if event.get("to_status"):
            change = (f'{chip(event["from_status"]) + " → " if event.get("from_status") else ""}{chip(event["to_status"])}')
        muted = "" if event.get("to_status") else " muted"
        parts.append(
            f'<div class="tl-item"><div class="tl-dot{muted}"></div>'
            f'<div class="tl-time">{fmt_dt(event["at"])}</div>'
            f'<div class="tl-act">{esc(event["action"])} {change}</div>'
            f'<div class="tl-who">{esc(event["actor"])} · {esc(event["role"])}</div>'
            + (f'<div class="tl-note">{esc(event["notes"])}</div>' if event.get("notes") else "")
            + "</div>"
        )
    md(f'<div class="tl">{"".join(parts)}</div>')


def qr_label_html(unit: dict[str, Any]) -> str:
    uri = S.qr_svg_data_uri(unit["unit_id"], scale=4)
    image = f'<img src="{uri}" alt="QR {esc(unit["unit_id"])}"/>' if uri else "<em>(segno belum terpasang)</em>"
    return (f'<div class="qr-label">{image}<div class="qr-id">{esc(unit["unit_id"])}</div>'
            f'<div class="qr-meta">{esc(unit["abo"])}{esc(unit["rhesus"])} · {esc(unit["component"])} · '
            f'{esc(unit["volume_ml"])} mL</div><div class="qr-meta">No. {esc(unit["bag_number"])} · ED '
            f'{fmt_date(unit["expiry_date"])}</div></div>')


def qr_grid(units: Sequence[dict[str, Any]]) -> None:
    md('<div class="qr-grid">' + "".join(qr_label_html(unit) for unit in units) + "</div>")


def label_sheet_html(units: Sequence[dict[str, Any]]) -> bytes:
    """Lembar label siap cetak (buka di browser lalu Ctrl+P)."""
    css = (".qr-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px}"
           ".qr-label{border:1px dashed #999;border-radius:8px;padding:8px;text-align:center;font-family:Arial,sans-serif;"
           "page-break-inside:avoid}.qr-label img{width:120px;height:120px}.qr-id{font-weight:700;font-size:13px}"
           ".qr-meta{font-size:11px;color:#333}h3{font-family:Arial,sans-serif}")
    body = "".join(qr_label_html(unit) for unit in units)
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>Label QR kantong</title><style>{css}</style>"
            f"</head><body><h3>Label QR kantong darah — BDRS (data dummy)</h3><div class='qr-grid'>{body}</div>"
            f"</body></html>").encode("utf-8")


# --------------------------------------------------------------------------
# Input khusus
# --------------------------------------------------------------------------
SCAN_MODES = ["Scanner / ketik", "Kamera", "Unggah foto QR"]


def scan_widget(key: str, label: str = "ID unit dari QR kantong") -> str:
    """Membaca ID unit: scanner USB (bertindak seperti keyboard), kamera, atau foto QR."""
    mode = st.segmented_control("Cara scan", SCAN_MODES, default=SCAN_MODES[0], key=f"{key}_mode") or SCAN_MODES[0]
    if mode == SCAN_MODES[0]:
        return S.normalize_id(st.text_input(label, key=f"{key}_text", placeholder="Arahkan scanner ke QR, atau ketik ID unit"))
    if mode == SCAN_MODES[1]:
        image = st.camera_input("Arahkan QR kantong ke kamera", key=f"{key}_cam")
    else:
        image = st.file_uploader("Unggah foto QR", type=["png", "jpg", "jpeg", "webp"], key=f"{key}_file")
    if image is None:
        return ""
    try:
        texts = S.decode_qr_image(image.getvalue())
    except S.WorkflowError as exc:
        st.warning(str(exc))
        return ""
    if not texts:
        st.warning("QR tidak terbaca. Coba lagi dengan cahaya cukup, atau ketik ID secara manual.")
        return ""
    st.success(f"QR terbaca: {texts[0]}")
    return S.normalize_id(texts[0])


def vitals_input(key: str, title: str) -> dict[str, str]:
    st.markdown(f"**{title}**")
    columns = st.columns(4)
    placeholders = ["120/80", "88", "36,8", "18"]
    return {
        field: column.text_input(field, key=f"{key}_{index}", placeholder=placeholders[index])
        for index, (field, column) in enumerate(zip(S.VITAL_FIELDS, columns))
    }


def checklist(items: Sequence[str], key: str) -> dict[str, bool]:
    return {item: st.checkbox(item, key=f"{key}_{index}") for index, item in enumerate(items)}
