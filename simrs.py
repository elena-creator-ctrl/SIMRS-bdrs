"""SIMRS BDRS — Blood Tracking System (prototipe, data dummy).

Jalankan:  python -m streamlit run simrs.py
"""
from __future__ import annotations

import time
from pathlib import Path

import streamlit as st

import bdrs_pages as P
import bdrs_perkiraan as F
import bdrs_popup as PU
import bdrs_store as S
import bdrs_suhu as T
import bdrs_ui as U

import addons  # tampilan & fitur tambahan

addons.install()

SESSION_TIMEOUT_SECONDS = 30 * 60
ASSETS = Path(__file__).resolve().parent / "assets"

st.set_page_config(page_title="SIMRS BDRS · Blood Tracking", page_icon="🩸", layout="wide",
                   initial_sidebar_state="expanded")


@st.cache_resource(show_spinner="Menyiapkan database & data contoh (sekali saja)…")
def _init_database() -> str:
    S.init_db(seed=True)
    T.init_table()
    return str(S.DB_PATH)


# --------------------------------------------------------------------------
# Daftar halaman: kunci -> (judul, ikon, fungsi, bagian, role yang boleh membuka)
# --------------------------------------------------------------------------
ALL = set(S.ROLES)
BDRS = {S.ROLE_PETUGAS, S.ROLE_KEPALA}
WARD = set(S.WARD_ROLES)
PAGE_DEFS = [
    ("dashboard", "Dashboard", ":material/dashboard:", P.page_dashboard, "Utama", ALL),
    ("notifikasi", "Notifikasi", ":material/notifications:", P.page_notifikasi, "Utama", ALL),
    ("penerimaan", "Penerimaan darah", ":material/move_to_inbox:", P.page_penerimaan, "Operasional BDRS", BDRS),
    ("pemeriksaan", "Pemeriksaan", ":material/fact_check:", P.page_pemeriksaan, "Operasional BDRS", BDRS),
    ("inventori", "Inventori", ":material/inventory_2:", P.page_inventori, "Operasional BDRS", BDRS | {S.ROLE_ADMIN}),
    ("permintaan", "Permintaan darah", ":material/assignment:", P.page_permintaan, "Operasional BDRS",
     BDRS | WARD | {S.ROLE_ADMIN}),
    ("sampel", "Sampel pasien", ":material/science:", P.page_sampel, "Operasional BDRS", BDRS | {S.ROLE_PERAWAT}),
    ("crossmatch", "Crossmatch", ":material/biotech:", P.page_crossmatch, "Operasional BDRS", BDRS),
    ("distribusi", "Distribusi", ":material/outbox:", P.page_distribusi, "Operasional BDRS", BDRS),
    ("transfusi", "Serah terima & transfusi", ":material/bloodtype:", P.page_transfusi, "Ruangan", WARD | BDRS),
    ("pemusnahan", "Pengembalian & pemusnahan", ":material/delete_sweep:", P.page_pemusnahan, "Operasional BDRS", BDRS),
    ("hemovigilans", "Hemovigilans", ":material/health_and_safety:", P.page_hemovigilans, "Operasional BDRS",
     BDRS | {S.ROLE_DOKTER, S.ROLE_PERAWAT}),
    ("pasokan", "Pasokan UTD", ":material/local_shipping:", P.page_pasokan, "Operasional BDRS", BDRS),
    ("pmi_permintaan", "Permintaan stok", ":material/inbox:", P.page_pmi_permintaan, "UTD PMI", {S.ROLE_PMI}),
    ("pmi_manifest", "Manifest pengiriman", ":material/local_shipping:", P.page_pmi_manifest, "UTD PMI", {S.ROLE_PMI}),
    ("pmi_retur", "Retur & recall", ":material/assignment_return:", P.page_pmi_retur, "UTD PMI", {S.ROLE_PMI}),
    ("perkiraan", "Perkiraan stok", ":material/trending_down:", F.page_perkiraan, "Operasional BDRS",
     BDRS | {S.ROLE_ADMIN}),
    ("suhu", "Suhu penyimpanan", ":material/thermostat:", T.page_suhu, "Operasional BDRS", BDRS | {S.ROLE_ADMIN}),
    ("scan", "QR & scan", ":material/qr_code_scanner:", P.page_scan, "Pelacakan", BDRS | {S.ROLE_ADMIN}),
    ("tracking", "Blood tracking", ":material/timeline:", P.page_tracking, "Pelacakan", BDRS | {S.ROLE_ADMIN}),
    ("laporan", "Laporan & ekspor", ":material/summarize:", P.page_laporan, "Manajemen", BDRS | {S.ROLE_ADMIN}),
    ("pengguna", "Pengguna & hak akses", ":material/manage_accounts:", P.page_pengguna, "Manajemen", {S.ROLE_ADMIN}),
    ("audit", "Audit log", ":material/history:", P.page_audit, "Manajemen", {S.ROLE_ADMIN, S.ROLE_KEPALA}),
    ("pengaturan", "Pengaturan ambang", ":material/tune:", P.page_pengaturan, "Manajemen", {S.ROLE_ADMIN, S.ROLE_KEPALA}),
    ("profil", "Profil saya", ":material/person:", P.page_profil, "Akun", ALL),
]
# Untuk peran ruangan, "Permintaan darah" & "Sampel" tampil di bagian Ruangan.
WARD_SECTION = {"permintaan", "sampel", "hemovigilans"}
BADGE_KEYS = {"pemeriksaan", "permintaan", "sampel", "crossmatch", "distribusi", "pemusnahan"}


# --------------------------------------------------------------------------
# Login
# --------------------------------------------------------------------------
def _fill_demo(username: str) -> None:
    st.session_state["login_user"] = username
    st.session_state["login_pass"] = S.DEMO_PASSWORD


def login_page() -> None:
    U.inject_css()
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        U.md(
            '<div class="login-hero"><div class="brand"><div class="brand-mark">BD</div><div>'
            '<div class="brand-name">SIMRS BDRS</div><div class="brand-sub">Blood Tracking System</div></div></div>'
            '<h1>Setiap kantong darah tercatat, terlacak, dan aman sampai ke pasien.</h1>'
            '<p>Sistem informasi Bank Darah Rumah Sakit: penerimaan dari UTD PMI, karantina & pemeriksaan, permintaan, '
            'crossmatch, distribusi dengan scan QR, transfusi, hingga hemovigilans.</p><ul>'
            '<li>Dashboard stok real-time per golongan & komponen</li>'
            '<li>Penerimaan banyak kantong sekaligus + QR otomatis</li>'
            '<li>Karantina & kedaluwarsa otomatis terblokir dari distribusi</li>'
            '<li>Timeline jejak kantong: siapa, kapan, status apa</li>'
            '<li>Notifikasi otomatis & laporan siap ekspor</li></ul>'
            '<br><span class="dummy-chip">PROTOTIPE · SELURUH DATA ADALAH DUMMY</span></div>')
    with right:
        st.write("")
        with st.container(key="login_card"):
            U.md('<p class="page-title">Masuk</p><p class="page-sub">Gunakan akun yang diberikan administrator SIMRS.</p>')
            with st.form("login", border=False):
                username = st.text_input("Username", key="login_user")
                password = st.text_input("Kata sandi", type="password", key="login_pass")
                submitted = st.form_submit_button("Masuk", type="primary", width="stretch")
            if submitted:
                try:
                    user = S.authenticate(username, password)
                except S.WorkflowError as exc:
                    st.error(str(exc))
                else:
                    st.session_state["user"] = user
                    st.session_state["last_active"] = time.time()
                    st.rerun()
            with st.expander("Lupa kata sandi?"):
                value = st.text_input("Username atau e-mail", key="forgot_value")
                if st.button("Kirim permintaan reset"):
                    try:
                        S.request_password_reset(value)
                        st.success("Permintaan diteruskan ke admin SIMRS. Admin akan menghubungi Anda setelah verifikasi identitas.")
                    except S.WorkflowError as exc:
                        st.error(str(exc))
            with st.expander("Akun demo (kata sandi semua: Demo1234)", expanded=True):
                for username_, full_name, role, unit in S.DEMO_ACCOUNTS:
                    cols = st.columns([1.2, 3.5, 1], vertical_alignment="center")
                    cols[0].markdown(f"`{username_}`")
                    cols[1].markdown(f"{full_name}<br><span class='li-sub'>{role}{' · ' + unit if unit else ''}</span>",
                                     unsafe_allow_html=True)
                    cols[2].button("Pakai", key=f"demo_{username_}", on_click=_fill_demo, args=(username_,))


def force_password_page() -> None:
    U.inject_css()
    me = U.user()
    U.page_title("Ganti kata sandi", "Akun baru / hasil reset wajib mengganti kata sandi sebelum memakai sistem", "Keamanan")
    with U.panel("force_pwd"):
        P.change_password_form(me)
    if st.button("Keluar"):
        logout()


def logout() -> None:
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()


# --------------------------------------------------------------------------
# Header & sidebar
# --------------------------------------------------------------------------
def _do_search() -> None:
    query = st.session_state.get("global_search", "").strip()
    if query:
        st.session_state["track_query"] = query
        st.session_state["go_tracking"] = True
        st.session_state["global_search"] = ""


def header(me: dict) -> None:
    with st.container(key="topbar"):
        _header_bar(me)
    if st.session_state.pop("go_tracking", False):
        U.go("tracking")


def _header_bar(me: dict) -> None:
    cols = st.columns([4, 3, 1.3, 1.2, 2.2], vertical_alignment="center")
    with cols[0]:
        U.md('<span class="dummy-chip">● PROTOTIPE · DATA DUMMY</span>')
    if U.has_page("tracking"):
        cols[1].text_input("Cari kantong", key="global_search", placeholder="🔎 Cari ID unit / no. kantong",
                           label_visibility="collapsed", on_change=_do_search)
    if U.has_page("scan") and cols[2].button("Pindai", icon=":material/qr_code_scanner:", width="stretch"):
        U.go("scan")
    unread = S.unread_count(me)
    with cols[3].popover(str(unread), icon=":material/notifications:", width="stretch"):
        rows = S.notifications_for(me, limit=6)
        if not rows:
            st.caption("Belum ada notifikasi.")
        for row in rows:
            unread_css = "" if row["read_at"] else " unread"
            U.md(f'<div class="notif{unread_css}"><div class="li-main">{U.esc(row["title"])}</div>'
                 f'<div class="li-sub">{U.esc(row["body"] or "")} · {U.fmt_time(row["created_at"])}</div></div>')
        b = st.columns(2)
        if b[0].button("Lihat semua", key="hdr_all", width="stretch"):
            U.go("notifikasi")
        if b[1].button("Tandai dibaca", key="hdr_read", width="stretch"):
            S.mark_read(me)
            st.rerun()
    with cols[4].popover(me["full_name"].split(",")[0][:22], icon=":material/account_circle:", width="stretch"):
        U.md(f'<b>{U.esc(me["full_name"])}</b><div class="li-sub">{U.esc(me["role"])}'
             f'{" · " + U.esc(me["service_unit"]) if me["service_unit"] else ""}</div>')
        if st.button("Profil & kata sandi", key="hdr_prof", width="stretch"):
            U.go("profil")
        if st.button("Keluar", key="hdr_out", icon=":material/logout:", width="stretch"):
            logout()


def sidebar_brand(me: dict) -> None:
    st.logo(str(ASSETS / "logo.svg"), size="large", icon_image=str(ASSETS / "logo_icon.svg"))


def sidebar_user(me: dict) -> None:
    with st.sidebar:
        U.md(f'<div class="side-user"><b>{U.esc(me["full_name"])}</b><br>{U.esc(me["role"])}'
             f'{"<br>" + U.esc(me["service_unit"]) if me["service_unit"] else ""}</div>')
        st.caption(f"Database: {S.DB_PATH.name}")


def wrap(fn, me: dict):
    def runner() -> None:
        U.inject_css()
        header(me)
        U.show_flash()
        PU.show_popups(me)
        fn()
    runner.__name__ = fn.__name__
    return runner


def build_navigation(me: dict):
    role = me["role"]
    badges = S.menu_badges() if role in BDRS else {}
    sections: dict[str, list] = {}
    U.PAGES.clear()
    for key, title, icon, fn, section, roles in PAGE_DEFS:
        if role not in roles:
            continue
        if role in WARD and key in WARD_SECTION:
            section = "Ruangan"
        if key == "permintaan" and role in WARD:
            title = "Permintaan darah unit"
        count = badges.get(key, 0) if key in BADGE_KEYS else 0
        if key == "notifikasi":
            count = S.unread_count(me)
        label = f"{title} ({count})" if count else title
        page = st.Page(wrap(fn, me), title=label, icon=icon, url_path=key, default=key == "dashboard")
        U.PAGES[key] = page
        sections.setdefault(section, []).append(page)
    return st.navigation(sections, expanded=True)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main() -> None:
    try:
        _init_database()
    except RuntimeError as exc:
        st.error(str(exc))
        st.stop()
    me = st.session_state.get("user")
    if me:
        if time.time() - st.session_state.get("last_active", 0) > SESSION_TIMEOUT_SECONDS:
            for key in list(st.session_state.keys()):
                del st.session_state[key]
            st.session_state["_flash"] = "Sesi berakhir setelah 30 menit tidak aktif. Silakan masuk kembali."
            me = None
        else:
            fresh = S.get_user(me["id"])
            if fresh is None:  # akun dinonaktifkan admin
                st.session_state.clear()
                me = None
            else:
                fresh["must_change_password"] = st.session_state["user"].get("must_change_password", 0) and \
                    fresh["must_change_password"]
                st.session_state["user"] = me = fresh
                st.session_state["last_active"] = time.time()
    if not me:
        U.show_flash()
        st.navigation([st.Page(login_page, title="Masuk", icon=":material/login:", url_path="login")],
                      position="hidden").run()
        return
    if me["must_change_password"]:
        st.navigation([st.Page(force_password_page, title="Ganti kata sandi", url_path="ganti-sandi")],
                      position="hidden").run()
        return
    now = time.time()
    if now - st.session_state.get("rules_checked", 0) > 60:
        S.refresh_rule_notifications()
        st.session_state["rules_checked"] = now
    sidebar_brand(me)
    navigation = build_navigation(me)
    sidebar_user(me)
    navigation.run()


main()
