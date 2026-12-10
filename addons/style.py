"""Gaya tambahan: animasi, interaksi mikro, ilustrasi login, dan tur pengenalan.

Dipasang SETELAH CSS asli bdrs_ui, jadi hanya menambah. Semua class baru
berawalan `ax-`. Animasi otomatis mati bila pengguna memilih
"kurangi gerakan" (prefers-reduced-motion) di perangkatnya.
"""
from __future__ import annotations

import streamlit as st

import bdrs_store as S
import bdrs_ui as U
from addons import illustrations as I

CSS = """
/* ============ Animasi masuk ============ */
@keyframes axUp { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:none; } }
@keyframes axFade { from { opacity:0; } to { opacity:1; } }
@keyframes axPop { 0% { transform:scale(.6); opacity:0; } 70% { transform:scale(1.12); } 100% { transform:scale(1); opacity:1; } }
@keyframes axPulse { 0%,100% { opacity:1; } 50% { opacity:.35; } }
@keyframes axRing { 0% { box-shadow:0 0 0 0 rgba(200,16,46,.45); } 70% { box-shadow:0 0 0 8px rgba(200,16,46,0); } 100% { box-shadow:0 0 0 0 rgba(200,16,46,0); } }
@keyframes axShimmer { from { background-position:-400px 0; } to { background-position:400px 0; } }
@keyframes axFloat { 0%,100% { transform:translateY(0); } 50% { transform:translateY(-6px); } }

.page-head { animation: axUp .38s cubic-bezier(.2,.8,.2,1) both; }
.kpi, .grp, .qr-label, .ucard, .banner, .ax-card, .ax-tile, .ax-loc, .ax-day, .ax-help, .ax-greet {
  animation: axUp .42s cubic-bezier(.2,.8,.2,1) both; }
[data-testid="stColumn"]:nth-child(2) .kpi, [data-testid="stColumn"]:nth-child(2) .ax-card { animation-delay:.04s; }
[data-testid="stColumn"]:nth-child(3) .kpi, [data-testid="stColumn"]:nth-child(3) .ax-card { animation-delay:.08s; }
[data-testid="stColumn"]:nth-child(4) .kpi, [data-testid="stColumn"]:nth-child(4) .ax-card { animation-delay:.12s; }
[data-testid="stColumn"]:nth-child(5) .kpi, [data-testid="stColumn"]:nth-child(5) .ax-card { animation-delay:.16s; }
[data-testid="stColumn"]:nth-child(n+6) .kpi { animation-delay:.2s; }
.grp:nth-child(2){animation-delay:.03s}.grp:nth-child(3){animation-delay:.06s}.grp:nth-child(4){animation-delay:.09s}
.grp:nth-child(5){animation-delay:.12s}.grp:nth-child(6){animation-delay:.15s}.grp:nth-child(7){animation-delay:.18s}
.grp:nth-child(8){animation-delay:.21s}
div[class*="st-key-panel_"] { animation: axUp .45s cubic-bezier(.2,.8,.2,1) both;
  transition: box-shadow .2s ease, border-color .2s ease; }
div[class*="st-key-panel_"]:hover { box-shadow: 0 12px 28px -20px rgba(14,15,18,.4); }
[data-testid="stDataFrame"] { animation: axFade .5s ease both; }
.tl-item { animation: axUp .4s ease both; }
.tl-item:nth-child(2){animation-delay:.05s}.tl-item:nth-child(3){animation-delay:.1s}
.tl-item:nth-child(4){animation-delay:.15s}.tl-item:nth-child(n+5){animation-delay:.2s}
.tl-dot { animation: axPop .45s ease both; }
.step .dot { animation: axPop .4s ease both; }
.step.cur .dot { animation: axPop .4s ease both, axRing 1.8s ease-out .5s infinite; }

/* ============ Interaksi mikro ============ */
.grp, .qr-label, .ucard { transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }
.grp:hover, .qr-label:hover { transform: translateY(-3px); box-shadow: 0 10px 22px -14px rgba(14,15,18,.35); }
[data-testid^="stBaseButton"] { transition: transform .08s ease, box-shadow .15s ease, filter .15s ease !important; }
[data-testid^="stBaseButton"]:active { transform: scale(.97); }
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  box-shadow: 0 8px 20px -8px rgba(200,16,46,.65); }
[data-testid="stSidebarNav"] a { transition: background .15s ease, padding-left .2s ease !important; }
[data-testid="stSidebarNav"] a:hover { padding-left: 14px; }
.notif.unread .li-main:before { animation: axPulse 1.6s ease-in-out infinite; }
.chip { transition: transform .12s ease; } .chip:hover { transform: translateY(-1px); }
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { transition: box-shadow .15s ease, border-color .15s ease; }
[data-baseweb="input"]:focus-within, [data-baseweb="textarea"]:focus-within { box-shadow: 0 0 0 3px rgba(200,16,46,.14); }
::-webkit-scrollbar { width:10px; height:10px; }
::-webkit-scrollbar-thumb { background:#C9CCD2; border-radius:9px; border:2px solid transparent; background-clip:padding-box; }

/* ============ Ilustrasi login ============ */
.login-hero { position: relative; overflow: hidden; padding-right:180px; }
.login-hero::after { content:""; position:absolute; right:22px; bottom:20px; width:150px; height:125px;
  background: url("__HERO__") no-repeat center / contain; opacity:.95; pointer-events:none;
  animation: axFloat 5s ease-in-out infinite; }
@media (max-width: 1100px) {
  .login-hero { padding-right:150px; }
  .login-hero::after { width:120px; height:104px; opacity:.5; }
}

/* ============ Komponen add-on ============ */
.ax-skeleton { height:14px; border-radius:6px; margin:8px 0;
  background: linear-gradient(90deg,#EEEFF2 0%,#F7F7F9 40%,#EEEFF2 80%); background-size:800px 100%;
  animation: axShimmer 1.2s linear infinite; }
.ax-empty { text-align:center; padding:22px 10px 14px 10px; color:#6B7079; }
.ax-empty-text { font-weight:700; color:#363B44; font-size:.9rem; margin-top:4px; }
.ax-empty-hint { font-size:.78rem; margin-top:2px; }
.ax-greet { display:flex; gap:12px; align-items:center; background:#fff; border:1px solid #E4E4E7; border-radius:14px;
  padding:12px 14px; margin-bottom:.8rem; border-left:4px solid var(--rc); }
.ax-greet-ic { width:46px; height:46px; border-radius:12px; display:flex; align-items:center; justify-content:center;
  background: color-mix(in srgb, var(--rc) 10%, white); }
.ax-greet-hi { font-weight:800; font-size:1.02rem; color:#0E0F12; }
.ax-greet-sub { font-size:.8rem; color:#6B7079; }
.ax-card { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:12px 14px; height:100%; }
.ax-card-t { font-size:.72rem; color:#6B7079; font-weight:700; text-transform:uppercase; letter-spacing:.05em; }
.ax-card-v { font-size:1.6rem; font-weight:800; color:#0E0F12; line-height:1.2; }
.ax-card-s { font-size:.78rem; color:#6B7079; }
.ax-legend { display:flex; flex-wrap:wrap; gap:6px 14px; font-size:.75rem; color:#5C616A; margin:.2rem 0 .6rem 0; }
.ax-legend i { display:inline-block; width:11px; height:11px; border-radius:3px; margin-right:5px; vertical-align:-1px; }

/* Peta penyimpanan */
.ax-map { display:grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap:12px; }
.ax-loc { background:#fff; border:1px solid #E4E4E7; border-radius:14px; overflow:hidden; }
.ax-loc-head { display:flex; justify-content:space-between; align-items:center; padding:10px 12px;
  background: linear-gradient(180deg,#FAFAFB,#F3F3F5); border-bottom:1px solid #EBECEF; }
.ax-loc-name { font-weight:800; font-size:.86rem; color:#0E0F12; }
.ax-loc-kind { font-size:.7rem; color:#6B7079; }
.ax-loc-n { font-weight:800; font-size:1.2rem; color:#C8102E; }
.ax-shelf { padding:12px; display:flex; flex-wrap:wrap; gap:10px 6px; min-height:64px;
  background: repeating-linear-gradient(180deg, transparent 0 58px, #E4E5E9 58px 60px); background-position: 0 4px; }
.ax-bag { width:42px; height:50px; border-radius:7px 7px 10px 10px; position:relative; display:flex; flex-direction:column;
  align-items:center; justify-content:flex-end; padding-bottom:4px; font-size:.64rem; font-weight:800; color:#fff;
  background: var(--c); box-shadow: inset 0 -10px 0 rgba(0,0,0,.12); transition: transform .15s ease; cursor:default; }
.ax-bag:before { content:""; position:absolute; top:-5px; left:50%; width:8px; height:6px; margin-left:-4px;
  border-radius:2px 2px 0 0; background:#B4B8BF; }
.ax-bag small { font-size:.55rem; font-weight:600; opacity:.9; }
.ax-bag:hover { transform: translateY(-3px) scale(1.06); z-index:2; }
.ax-bag.exp { outline:2px dashed #0E0F12; outline-offset:1px; }
.ax-bag.rc { background: repeating-linear-gradient(45deg, var(--c) 0 6px, #0E0F12 6px 9px); }
.ax-none { font-size:.78rem; color:#9AA0A8; padding:14px 2px; }

/* Kalender kedaluwarsa */
.ax-cal { display:grid; grid-template-columns: repeat(7, minmax(0,1fr)); gap:6px; }
.ax-dow { font-size:.7rem; color:#6B7079; font-weight:700; text-align:center; text-transform:uppercase; }
.ax-day { border-radius:10px; padding:7px 8px; min-height:62px; border:1px solid #E4E4E7; background:#fff; position:relative; }
.ax-day.blank { background:transparent; border-color:transparent; animation:none; }
.ax-day-d { font-size:.72rem; color:#6B7079; font-weight:700; }
.ax-day-n { font-size:1.25rem; font-weight:800; color:#0E0F12; text-align:right; margin-top:4px; }
.ax-day.l1 { background:#FDEBEE; border-color:#F7C9D1; } .ax-day.l2 { background:#F8B9C4; border-color:#F09AAA; }
.ax-day.l3 { background:#E5546D; border-color:#D63A55; } .ax-day.l4 { background:#A00D27; border-color:#8F0B21; }
.ax-day.l3 .ax-day-n, .ax-day.l4 .ax-day-n, .ax-day.l3 .ax-day-d, .ax-day.l4 .ax-day-d { color:#fff; }
.ax-day.today { box-shadow: 0 0 0 2px #0E0F12 inset; }
.ax-day.warn:after { content:""; position:absolute; left:8px; right:8px; bottom:5px; height:3px; border-radius:2px; background:#D9911A; }

/* Mode monitor */
.ax-mon-head { display:flex; justify-content:space-between; align-items:center; background:#0E0F12; color:#fff;
  border-radius:16px; padding:14px 20px; margin-bottom:12px; }
.ax-mon-head b { font-size:1.4rem; } .ax-mon-clock { font-size:2rem; font-weight:800; font-variant-numeric:tabular-nums; }
.ax-mon-grid { display:grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap:12px; }
.ax-tile { border-radius:16px; padding:16px; background:#fff; border:2px solid #E4E4E7; display:flex; gap:14px; align-items:center; }
.ax-tile-n { font-size:3.2rem; font-weight:800; line-height:1; color:#0E0F12; font-variant-numeric:tabular-nums; }
.ax-tile-s { font-size:.85rem; color:#6B7079; font-weight:600; }
.ax-tile.low { border-color:#F2C46F; background:#FFF8EB; } .ax-tile.out { border-color:#C8102E; background:#FDEBEE; }
.ax-tile.out .ax-tile-n { color:#C8102E; animation: axPulse 1.6s ease-in-out infinite; }
.ax-mon-list .li { font-size:1rem; }

/* Bantuan & tentang */
.ax-help { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:12px 14px; margin-bottom:8px; }
.ax-help b { color:#0E0F12; } .ax-help p { margin:.2rem 0 0 0; font-size:.86rem; color:#363B44; }
.ax-steps { counter-reset: ax; list-style:none; padding-left:0; margin:.3rem 0; }
.ax-steps li { counter-increment: ax; position:relative; padding:6px 0 6px 36px; font-size:.88rem; color:#363B44; }
.ax-steps li:before { content: counter(ax); position:absolute; left:0; top:4px; width:24px; height:24px; border-radius:50%;
  background:#C8102E; color:#fff; font-weight:800; font-size:.75rem; display:flex; align-items:center; justify-content:center; }
.ax-team { display:grid; grid-template-columns: repeat(auto-fill, minmax(180px,1fr)); gap:10px; }
.ax-member { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:12px; display:flex; gap:10px; align-items:center; }
.ax-av { width:38px; height:38px; border-radius:50%; background:linear-gradient(145deg,#E01E3C,#8F0B21); color:#fff;
  font-weight:800; display:flex; align-items:center; justify-content:center; flex:none; }
.ax-member small { color:#6B7079; display:block; line-height:1.3; margin-top:2px; }

/* Checklist */
.ax-prog { height:12px; border-radius:8px; background:#F0F0F3; overflow:hidden; margin:.35rem 0 .2rem 0; }
.ax-prog > span { display:block; height:100%; border-radius:8px; background: linear-gradient(90deg,#8F0B21,#C8102E);
  transform-origin:left; animation: axGrow .8s cubic-bezier(.2,.8,.2,1) both; }
@keyframes axGrow { from { transform: scaleX(0); } }

/* Papan permintaan ruangan */
.ax-col-head { display:flex; justify-content:space-between; align-items:center; font-weight:800; font-size:.8rem;
  color:#363B44; text-transform:uppercase; letter-spacing:.04em; padding:6px 2px 8px 2px; border-bottom:3px solid var(--sc); margin-bottom:8px; }
.ax-col-head span { background:var(--sc); color:#fff; border-radius:99px; padding:1px 9px; font-size:.75rem; }
.ax-req { background:#fff; border:1px solid #E4E4E7; border-radius:12px; padding:10px 12px; margin-bottom:4px;
  border-left:4px solid var(--sc); animation: axUp .4s ease both; }
.ax-req.cito { box-shadow: 0 0 0 2px rgba(200,16,46,.25); }
.ax-req-id { font-weight:800; font-size:.82rem; color:#0E0F12; }
.ax-req-p { font-size:.8rem; color:#363B44; margin-top:2px; }
.ax-req-next { font-size:.78rem; color:#0E0F12; background:#F6F6F8; border-radius:8px; padding:6px 8px; margin-top:7px; }
.ax-req-next b { color:var(--sc); }
.ax-mini { height:6px; border-radius:6px; background:#EFEFF2; margin-top:7px; overflow:hidden; }
.ax-mini > i { display:block; height:100%; background:var(--sc); border-radius:6px; }
.ax-col-empty { font-size:.78rem; color:#9AA0A8; padding:8px 2px; }

/* ============ Tampilan HP & tablet ============ */
@media (max-width: 900px) {
  .ax-mon-grid { grid-template-columns: repeat(2, minmax(0,1fr)); }
  .ax-tile-n { font-size: 2.4rem; }
  .ax-mon-head b { font-size:1.1rem; } .ax-mon-clock { font-size:1.6rem; }
  .ax-map { grid-template-columns: 1fr; }
}
@media (max-width: 640px) {
  .ax-cal { gap:3px; }
  .ax-day { min-height:46px; padding:4px 5px; border-radius:7px; }
  .ax-day-d { font-size:.56rem; } .ax-day-n { font-size:.95rem; margin-top:0; } .ax-dow { font-size:.6rem; }
  .ax-day.warn:after { left:4px; right:4px; bottom:3px; height:2px; }
  .ax-bag { width:36px; height:44px; font-size:.58rem; }
  .ax-shelf { background-size: 100% 54px; }
  .ax-tile { padding:10px; gap:8px; } .ax-tile .ax-drop { width:40px; height:40px; } .ax-tile-n { font-size:2rem; }
  .ax-mon-head { padding:10px 14px; } .ax-mon-clock { font-size:1.3rem; }
  .ax-team { grid-template-columns: 1fr 1fr; }
  .ax-card-v { font-size:1.3rem; }
  .ax-greet { padding:10px; } .ax-greet-ic { width:38px; height:38px; }
  .login-hero { padding-right:30px; }
  .login-hero::after { display:none; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation: none !important; transition: none !important; }
}
"""

DARK_CSS = """
/* Mode gelap: seluruh halaman dibalik warnanya, lalu bagian yang sudah gelap atau berupa gambar
   dibalik lagi supaya kembali ke warna aslinya. Tidak mengubah CSS asli. */
html { background:#fff; filter: invert(1) hue-rotate(180deg); }
img, video, picture, [data-testid="stSidebar"], .login-hero, .ax-mon-head, .kpi.kpi-dark, .qr-label svg, [data-testid="stImage"] {
  filter: invert(1) hue-rotate(180deg); }
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"] { background:#E9E9EC !important; }
div[class*="st-key-panel_"], .kpi:not(.kpi-dark), .grp, .ax-card, .ax-loc, .ax-day, .ax-tile, .ax-help, .ax-greet, .ax-member, .ax-req,
.ax-empty, [data-testid="stExpander"], .ucard, .banner { background-color:#F1F1F3 !important; }
.ax-loc-head { background:#E4E4E8 !important; }
[data-testid="stSidebar"] img, [data-testid="stSidebar"] svg, .kpi.kpi-dark img { filter:none !important; }
"""

TOUR = {
    S.ROLE_PETUGAS: [
        "Dashboard menampilkan stok per golongan, kantong mendekati kedaluwarsa, dan aktivitas terbaru.",
        "Penerimaan darah: catat banyak kantong sekaligus, label QR dibuat otomatis.",
        "Kantong baru berstatus Karantina sampai lolos Pemeriksaan.",
        "Alur permintaan: Permintaan → Sampel → Crossmatch → Distribusi (wajib scan QR).",
        "Fitur tambahan: Peta penyimpanan, Kalender kedaluwarsa, Ringkasan shift, dan Checklist harian.",
    ],
    S.ROLE_KEPALA: [
        "Dashboard dan Analitik & tren untuk memantau stok dan pemakaian.",
        "Setujui pemusnahan di menu Pengembalian & pemusnahan.",
        "Atur ambang peringatan di Pengaturan ambang.",
        "Kelola daftar tugas di Checklist harian dan pantau kepatuhannya.",
    ],
    S.ROLE_ADMIN: [
        "Kelola akun dan role di Pengguna & hak akses.",
        "Pantau semua tindakan di Audit log.",
        "Lihat Analitik & tren serta Laporan & ekspor.",
    ],
    S.ROLE_DOKTER: [
        "Buat permintaan darah dari menu Ruangan.",
        "Pantau status permintaan unit Anda sampai darah siap diambil.",
        "Laporkan dan tinjau reaksi transfusi di Hemovigilans.",
        "Papan permintaan menampilkan semua permintaan unit Anda dan langkah berikutnya.",
    ],
    S.ROLE_PERAWAT: [
        "Ambil dan kirim sampel pasien dari menu Sampel pasien.",
        "Saat menerima kantong: verifikasi dua petugas dan scan QR.",
        "Catat tanda vital sebelum, 15 menit, dan sesudah transfusi.",
        "Papan permintaan menunjukkan permintaan mana yang perlu sampel atau siap diambil.",
    ],
    S.ROLE_UNIT: [
        "Buat dan pantau permintaan darah untuk unit Anda.",
        "Notifikasi memberi tahu saat permintaan disetujui atau darah siap.",
        "Papan permintaan menampilkan semua permintaan aktif unit Anda sekaligus.",
    ],
    S.ROLE_PMI: [
        "Tanggapi permintaan stok dari rumah sakit.",
        "Kirim kantong lewat Manifest pengiriman.",
        "Putuskan retur dan terbitkan recall di Retur & recall.",
        "Kebutuhan stok RS menampilkan golongan yang menipis agar UTD bisa bersiap.",
    ],
}


# Latar bergerak khusus halaman login (dipasang hanya bila belum masuk)
LOGIN_BG_CSS = """
.stApp { background:#FFF5F6 !important; }
[data-testid="stHeader"] { background:transparent !important; }
/* konten utama di atas lapisan latar; lapisan latar tidak menerima klik */
[data-testid="stMain"] { position:relative; z-index:1; background:transparent !important; }
div[data-testid="stElementContainer"]:has(.ax-bg),
div[data-testid="stElementContainer"]:has(iframe[srcdoc*="axDrops"]) { position:absolute; height:0; margin:0; overflow:hidden; }
/* rona warna lembut yang bergeser sangat pelan */
[data-testid="stAppViewContainer"]::before {
  content:""; position:fixed; inset:-30%; pointer-events:none; z-index:0;
  background:
    radial-gradient(closest-side at 18% 28%, rgba(244,150,166,.30), transparent),
    radial-gradient(closest-side at 82% 18%, rgba(255,190,200,.34), transparent),
    radial-gradient(closest-side at 72% 82%, rgba(214,142,156,.22), transparent),
    radial-gradient(closest-side at 22% 86%, rgba(255,205,212,.36), transparent);
  filter: blur(40px);
  animation: axBlob 26s ease-in-out infinite alternate; }
.ax-bg { position:fixed; inset:0; z-index:-1; pointer-events:none; overflow:hidden; }
/* eritrosit: gambar SVG (tampak depan bikonkaf / tampak samping), warna lewat kelas p0-p3 */
.ax-bg .e { position:absolute; left:0; top:0; width:var(--s); height:var(--s); opacity:var(--o);
  background: no-repeat center / contain; will-change:transform; backface-visibility:hidden; }
.ax-bg .e.blur { filter: blur(var(--b)); }
.ax-bg .e.d { animation: axDrift var(--d) ease-in-out var(--w) infinite alternate; }
.ax-bg .e.m { animation: axPath var(--d) linear var(--w) infinite; }
__RBC_CLASSES__
/* kartu login kiri bercahaya lembut (tata letak dan warna kartu tidak diubah) */
.login-hero { animation: axBeat 3.2s ease-in-out infinite; }
@keyframes axBlob {
  0%   { transform: translate(0,0) rotate(0deg) scale(1); }
  50%  { transform: translate(5%,-4%) rotate(14deg) scale(1.08); }
  100% { transform: translate(-4%,5%) rotate(-10deg) scale(1.03); } }
/* melayang di sekitar titik asal (tetap tersebar merata) */
@keyframes axDrift {
  0%   { transform: translate(var(--px), var(--py)) rotate(var(--a0)) scaleY(var(--sy)); }
  33%  { transform: translate(calc(var(--px) + var(--x1)), calc(var(--py) + var(--y1))) rotate(var(--a1)) scaleY(var(--sy)); }
  66%  { transform: translate(calc(var(--px) + var(--x2)), calc(var(--py) + var(--y2))) rotate(var(--a2)) scaleY(var(--sy)); }
  100% { transform: translate(calc(var(--px) + var(--x3)), calc(var(--py) + var(--y3))) rotate(var(--a3)) scaleY(var(--sy)); } }
/* mengalir melintasi layar: kiri-kanan, kanan-kiri, diagonal, atas-bawah */
@keyframes axPath {
  0%   { transform: translate(var(--sx), var(--sy0)) rotate(var(--a0)) scaleY(var(--sy)); }
  50%  { transform: translate(calc((var(--sx) + var(--ex)) / 2 + var(--wx)), calc((var(--sy0) + var(--ey)) / 2 + var(--wy)))
                    rotate(var(--a1)) scaleY(var(--sy)); }
  100% { transform: translate(var(--ex), var(--ey)) rotate(var(--a2)) scaleY(var(--sy)); } }
@keyframes axBeat {
  0%, 100% { box-shadow: 0 20px 44px rgba(200,16,46,.14); }
  15% { box-shadow: 0 20px 60px rgba(214,90,115,.30); }
  30% { box-shadow: 0 20px 46px rgba(200,16,46,.16); }
  45% { box-shadow: 0 20px 56px rgba(214,90,115,.26); } }
@media (prefers-reduced-motion: reduce) {
  [data-testid="stAppViewContainer"]::before, .ax-bg *, .login-hero { animation:none !important; } }
"""

# Palet eritrosit lembut: (tepi, tengah, pucat bagian tengah)
_RBC_PALETTE = [
    ("#EC8197", "#F4A7B6", "#FBD6DE"),  # soft pink
    ("#F59AAE", "#F9BCC8", "#FDE3E8"),  # blush pink
    ("#C8808E", "#DDA5B0", "#F0D3D9"),  # dusty rose
    ("#E2667E", "#EE97A7", "#F8CBD3"),  # pale red
]


def _rbc_svg(rim: str, mid: str, pale: str, side: bool) -> str:
    """Eritrosit: tampak depan (cakram bikonkaf, tengah pucat) atau tampak samping (bentuk 'dumbbell')."""
    if side:
        return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><defs>"
                f"<linearGradient id='s' x1='0' x2='1'><stop offset='0' stop-color='{rim}'/><stop offset='.3' stop-color='{mid}'/>"
                f"<stop offset='.5' stop-color='{pale}'/><stop offset='.7' stop-color='{mid}'/><stop offset='1' stop-color='{rim}'/>"
                "</linearGradient></defs>"
                "<path d='M4 50 C4 31 22 30 34 36 C44 40 56 40 66 36 C78 30 96 31 96 50 C96 69 78 70 66 64 "
                "C56 60 44 60 34 64 C22 70 4 69 4 50Z' fill='url(#s)'/>"
                "<path d='M12 44 C16 38 24 38 30 42' stroke='#fff' stroke-opacity='.45' stroke-width='2.5' "
                "fill='none' stroke-linecap='round'/></svg>")
    return ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><defs>"
            f"<radialGradient id='f' cx='.5' cy='.5' r='.5'><stop offset='0' stop-color='{pale}'/>"
            f"<stop offset='.34' stop-color='{pale}'/><stop offset='.6' stop-color='{mid}'/><stop offset='.84' stop-color='{rim}'/>"
            f"<stop offset='.95' stop-color='{rim}' stop-opacity='.8'/><stop offset='1' stop-color='{rim}' stop-opacity='0'/>"
            "</radialGradient><radialGradient id='h' cx='.62' cy='.64' r='.3'>"
            f"<stop offset='0' stop-color='{rim}' stop-opacity='.35'/><stop offset='1' stop-color='{rim}' stop-opacity='0'/>"
            "</radialGradient></defs><circle cx='50' cy='50' r='48' fill='url(#f)'/>"
            "<circle cx='50' cy='50' r='22' fill='url(#h)'/>"
            "<path d='M22 34 A32 32 0 0 1 44 18' stroke='#fff' stroke-opacity='.5' stroke-width='3' fill='none' "
            "stroke-linecap='round'/></svg>")


def _rbc_classes() -> str:
    rules = []
    for i, (rim, mid, pale) in enumerate(_RBC_PALETTE):
        for kind, side in (("f", False), ("s", True)):
            uri = I.data_uri(_rbc_svg(rim, mid, pale, side)).replace('"', "%22")
            rules.append(f'.ax-bg .e.p{i}{kind} {{ background-image:url("{uri}"); }}')
    return "\n".join(rules)


def _login_layer() -> str:
    """Lapisan latar login: banyak eritrosit tembus pandang, tersebar merata (grid berjitter) dan mengalir.

    Posisi, ukuran, orientasi, arah, dan kecepatan diacak sekali dengan seed tetap agar tampilan konsisten.
    """
    import random
    rnd = random.Random(20261209)
    parts = []

    def look() -> tuple[str, str]:
        side = rnd.random() < .28
        size = rnd.choice([rnd.uniform(14, 24), rnd.uniform(24, 40), rnd.uniform(24, 40), rnd.uniform(40, 66)])
        cls = f"e p{rnd.randrange(len(_RBC_PALETTE))}{'s' if side else 'f'}"
        if size < 20 or rnd.random() < .12:
            cls += " blur"
        sy = 1 if side else rnd.choice([1, 1, rnd.uniform(.55, .9)])      # cakram miring = tampak lonjong
        a0 = rnd.randint(0, 359)
        style = (f"--s:{size:.0f}px;--o:{rnd.uniform(.35, .8):.2f};--b:{rnd.uniform(.8, 2.2):.1f}px;--sy:{sy:.2f};"
                 f"--a0:{a0}deg;--a1:{a0 + rnd.randint(-70, 70)}deg;--a2:{a0 + rnd.randint(-140, 140)}deg;"
                 f"--a3:{a0 + rnd.randint(-90, 90)}deg;")
        return cls, style

    # 1) grid berjitter 11 x 7: setiap petak punya satu sel yang melayang di sekitarnya -> merata, tidak ada area kosong
    cols, rows = 11, 7
    for r in range(rows):
        for c in range(cols):
            cls, style = look()
            px, py = (c + rnd.uniform(.1, .9)) / cols * 100, (r + rnd.uniform(.1, .9)) / rows * 100
            dur = rnd.uniform(16, 38)
            moves = "".join(f"--x{i}:{rnd.uniform(-3.2, 3.2):.1f}vw;--y{i}:{rnd.uniform(-3.5, 3.5):.1f}vh;" for i in (1, 2, 3))
            parts.append(f"<i class='{cls} d' style='{style}--px:{px:.1f}vw;--py:{py:.1f}vh;{moves}"
                         f"--d:{dur:.1f}s;--w:-{rnd.uniform(0, dur):.1f}s'></i>")

    # 2) aliran: kiri->kanan, kanan->kiri, diagonal, atas->bawah, dengan kecepatan dan lengkung berbeda
    for k in range(26):
        cls, style = look()
        lane = rnd.uniform(0, 100)
        kind = k % 5
        if kind == 0:   sx, sy0, ex, ey = "-8vw", f"{lane:.0f}vh", "108vw", f"{lane + rnd.uniform(-12, 12):.0f}vh"
        elif kind == 1: sx, sy0, ex, ey = "108vw", f"{lane:.0f}vh", "-8vw", f"{lane + rnd.uniform(-12, 12):.0f}vh"
        elif kind == 2: sx, sy0, ex, ey = f"{lane - 40:.0f}vw", "-8vh", f"{lane + 40:.0f}vw", "108vh"
        elif kind == 3: sx, sy0, ex, ey = f"{lane + 30:.0f}vw", "-8vh", f"{lane - 30:.0f}vw", "108vh"
        else:           sx, sy0, ex, ey = f"{lane:.0f}vw", "-8vh", f"{lane + rnd.uniform(-8, 8):.0f}vw", "108vh"
        dur = rnd.uniform(34, 75)
        parts.append(f"<i class='{cls} m' style='{style}--sx:{sx};--sy0:{sy0};--ex:{ex};--ey:{ey};"
                     f"--wx:{rnd.uniform(-6, 6):.1f}vw;--wy:{rnd.uniform(-6, 6):.1f}vh;"
                     f"--d:{dur:.1f}s;--w:-{rnd.uniform(0, dur):.1f}s'></i>")
    return f"<div class='ax-bg' aria-hidden='true'>{''.join(parts)}</div>"


@st.dialog("Selamat datang di SIMRS BDRS", width="medium")
def _tour_dialog(me: dict) -> None:
    U.md(I.greeting(me["full_name"], me["role"], "tur singkat 1 menit"))
    steps = "".join(f"<li>{U.esc(text)}</li>" for text in TOUR.get(me["role"], []))
    U.md(f"<ol class='ax-steps'>{steps}</ol>")
    st.caption("Tur ini bisa dibuka lagi dari menu Akun → Pusat bantuan.")
    if st.button("Mengerti, mulai bekerja", type="primary", width="stretch"):
        st.rerun()


def inject() -> None:
    hero = I.data_uri(I.LOGIN_HERO).replace('"', "%22")
    U.md(f"<style>{CSS.replace('__HERO__', hero)}</style>")
    me = st.session_state.get("user")
    if not me:
        U.md(f"<style>{LOGIN_BG_CSS.replace('__RBC_CLASSES__', _rbc_classes())}</style>{_login_layer()}")
        from addons import drops  # mini karakter tetesan darah (hanya di halaman login)
        drops.render()
    if me and not me.get("must_change_password"):
        with st.sidebar:
            # Nilai disimpan di "ax_dark" (bukan key widget) agar tetap aktif saat pindah halaman.
            st.toggle("Mode gelap", value=bool(st.session_state.get("ax_dark")), key="ax_dark_w",
                      help="Tampilan gelap untuk ruangan redup atau shift malam",
                      on_change=lambda: st.session_state.update(ax_dark=st.session_state["ax_dark_w"]))
    if st.session_state.get("ax_dark"):
        U.md(f"<style>{DARK_CSS}</style>")
    if me and not me.get("must_change_password") and not st.session_state.get("ax_tour_seen"):
        st.session_state["ax_tour_seen"] = True
        _tour_dialog(me)
