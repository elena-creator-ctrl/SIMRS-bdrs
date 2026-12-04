"""SIMRS untuk Bank Darah Rumah Sakit dan Blood Tracking."""

from __future__ import annotations

import html
import json
import time
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from bdrs_store import (
    ALLOWED_TRANSITIONS,
    DB_PATH,
    WorkflowError,
    begin_transfusion,
    authenticate_user,
    change_user_password,
    cancel_order,
    complete_transfusion,
    connect_db,
    create_order,
    create_replacement_sample,
    dashboard_summary,
    decide_sample,
    fetch_all,
    fetch_one,
    handover_unit,
    history_for_unit,
    init_db,
    list_diagrams,
    register_unit,
    recall_donor_units,
    report_reaction,
    return_undelivered,
    save_crossmatch,
    stock_minimum_warnings,
    transition_unit,
)


st.set_page_config(
    page_title="SIMRS · Modul BDRS",
    page_icon="🩸",
    layout="wide",
    initial_sidebar_state="expanded",
)

ROLE_PAGES = {
    "Dokter": ["Dashboard", "Order Darah", "Blood Tracking", "Alur Sistem"],
    "Perawat": ["Dashboard", "Serah Terima & Transfusi", "Blood Tracking", "Alur Sistem"],
    "Petugas BDRS": [
        "Dashboard", "Sampel & Crossmatch", "Stok Kantong", "Blood Tracking", "Audit Log", "Alur Sistem"
    ],
}
PAGE_ICONS = {
    "Dashboard": "▦",
    "Order Darah": "＋",
    "Sampel & Crossmatch": "⌕",
    "Stok Kantong": "◉",
    "Serah Terima & Transfusi": "⇄",
    "Blood Tracking": "⌖",
    "Audit Log": "≡",
    "Alur Sistem": "⌘",
}
BLOOD_GROUPS = ["O+", "O-", "A+", "A-", "B+", "B-", "AB+", "AB-"]
COMPONENTS = ["PRC", "WB", "FFP", "TC", "Cryoprecipitate"]
VITAL_FIELDS = ["Tekanan darah", "Nadi (x/menit)", "Suhu (°C)", "Respirasi (x/menit)", "SpO₂ (%)"]


def run_query(sql: str, params: tuple = ()) -> list[dict]:
    return fetch_all(sql, params)


def show_action_error(action) -> bool:
    try:
        action()
        return True
    except (WorkflowError, ValueError) as exc:
        st.error(str(exc))
        return False
    except Exception as exc:  # Keep a visible app message if SQLite rejects an unexpected state.
        st.error(f"Aksi gagal disimpan: {exc}")
        return False


def actor_name() -> str:
    user = st.session_state.get("current_user") or {}
    return user.get("display_name", "Pengguna SIMRS")


def login_page() -> None:
    st.markdown("<div style='height:5vh'></div>", unsafe_allow_html=True)
    left, center, right = st.columns([1, 1.15, 1])
    with center:
        st.markdown("## SIMRS · Modul BDRS")
        st.caption("Masuk dengan akun petugas untuk membuka dashboard dan alur kerja.")
        with st.container(border=True):
            with st.form("login_form"):
                username = st.text_input("Username", placeholder="contoh: dokter.demo", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("Masuk", type="primary", width="stretch")
            if submitted:
                user = authenticate_user(username, password)
                if user is None:
                    st.error("Username atau password salah, atau akun tidak aktif.")
                else:
                    st.session_state.current_user = user
                    st.session_state.last_activity = time.time()
                    st.rerun()
        with st.expander("Akun awal untuk demo lokal"):
            st.warning("Kredensial awal hanya untuk data dummy. Ganti password saat pertama masuk.")
            st.code("dokter.demo / DemoDokter!2026\nperawat.demo / DemoPerawat!2026\nbdrs.demo / DemoBDRS!2026")


def password_change_panel(*, forced: bool = False) -> bool:
    user = st.session_state.current_user
    st.title("Buat password baru" if forced else "Keamanan akun")
    if forced:
        st.warning("Password awal demo harus diganti sebelum menggunakan aplikasi.")
    with st.form("change_password_form"):
        current = st.text_input("Password saat ini", type="password", autocomplete="current-password")
        new = st.text_input("Password baru (minimal 12 karakter)", type="password", autocomplete="new-password")
        confirm = st.text_input("Ulangi password baru", type="password", autocomplete="new-password")
        submitted = st.form_submit_button("Simpan password", type="primary")
    if submitted:
        if new != confirm:
            st.error("Konfirmasi password tidak sama.")
            return False
        if show_action_error(lambda: change_user_password(user["username"], current, new)):
            user["must_change_password"] = False
            st.session_state.current_user = user
            st.success("Password berhasil diperbarui.")
            return True
    return False


def show_banner() -> None:
    st.markdown(
        """<div class="bdrs-top-banner"><span class="bdrs-banner-mark">+</span>
        <span><strong>SIMRS</strong><small>Bank Darah Rumah Sakit · Blood Tracking</small></span></div>""",
        unsafe_allow_html=True,
    )


def add_styles() -> None:
    st.markdown(
        """
        <style>
        .stApp{background:#f5f8f6;color:#18352a}
        [data-testid="stSidebar"]{background:#fff;border-right:1px solid #dce6e0}
        [data-testid="stSidebar"] h1,[data-testid="stSidebar"] h2{color:#0f513f}
        [data-testid="stSidebar"] [data-testid="stMarkdownContainer"],
        [data-testid="stSidebar"] label,
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"]{color:#42574d!important}
        [data-testid="stSidebar"] [data-baseweb="select"]>div,
        [data-testid="stSidebar"] input{background:#fff!important;color:#18352a!important;border-color:#cbd8d0!important}
        [data-testid="stSidebar"] [role="radiogroup"] label{color:#33483e!important;border-radius:10px;padding:8px 10px;transition:background .15s ease,color .15s ease}
        [data-testid="stSidebar"] [role="radiogroup"] label:hover{background:#f0f6f2!important;color:#0f513f!important}
        [data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked){background:#e8f2ec!important;color:#0f513f!important;font-weight:700}
        .block-container{padding-top:2.1rem;padding-bottom:3rem;max-width:1600px}
        .bdrs-top-banner{display:flex;align-items:center;gap:13px;box-sizing:border-box;width:100%;min-height:74px;
          padding:14px 20px;margin:0 0 1.35rem;border-radius:13px;background:linear-gradient(115deg,#0b4939,#176b53);
          color:#fff;line-height:1.5;font-size:15px;overflow:visible;box-shadow:0 7px 20px #0f513f20}
        .bdrs-top-banner *{box-sizing:border-box}
        .bdrs-banner-copy{display:flex;flex-direction:column;justify-content:center;min-width:0;padding:2px 0}
        .bdrs-top-banner strong{display:block;color:#fff;font-size:15px;letter-spacing:.02em;line-height:1.5;margin:0}
        .bdrs-top-banner small{display:block;color:#e3f0e8;font-size:12px;font-weight:450;line-height:1.5;margin:2px 0 0}
        .bdrs-banner-mark{width:38px;height:38px;flex:0 0 38px;display:grid;place-items:center;border-radius:11px;
          background:#ffffff1f;color:#fff;font-size:24px;font-weight:500;line-height:1}
        [data-testid="stMetric"]{background:#fff;border:1px solid #dce6e0;padding:17px 19px;border-radius:13px;box-shadow:0 6px 20px #123b2d0b;transition:transform .15s ease,box-shadow .15s ease}
        [data-testid="stMetric"]:hover{transform:translateY(-2px);box-shadow:0 10px 24px #123b2d14}
        [data-testid="stMetricLabel"]{color:#66766e}[data-testid="stMetricValue"]{color:#0f513f}
        [data-testid="stWidgetLabel"] p,[data-testid="stWidgetLabel"] label{color:#42574d!important}
        h1,h2,h3{color:#183c2e} h1{letter-spacing:-.035em} h2,h3{letter-spacing:-.02em}
        div[data-testid="stForm"]{background:#fff;border:1px solid #e1e9e4;padding:18px;border-radius:13px;box-shadow:0 4px 16px #123b2d08}
        [data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,[data-testid="stTextArea"] textarea,
        [data-baseweb="select"]>div{background:#fff!important;color:#18352a!important;border:1px solid #cbd8d0!important;border-radius:9px!important}
        [data-testid="stTextInput"] input:focus,[data-testid="stNumberInput"] input:focus,
        [data-testid="stTextArea"] textarea:focus{border-color:#0f7357!important;box-shadow:0 0 0 3px #0f73571c!important}
        .stButton>button,[data-testid="stFormSubmitButton"] button{min-height:42px;padding:0 16px;border-radius:9px;font-weight:650;transition:all .15s ease}
        button[kind="primary"]{background:#0f513f!important;color:#fff!important;border:1px solid #0f513f!important}
        button[kind="primary"]:hover{background:#176b53!important;border-color:#176b53!important;box-shadow:0 5px 13px #0f513f26;transform:translateY(-1px)}
        button[kind="secondary"]{background:#fff!important;color:#0f513f!important;border:1px solid #b9cec1!important}
        button[kind="secondary"]:hover{background:#edf5f0!important;border-color:#0f7357!important}
        [data-testid="stExpander"]{border:1px solid #dce6e0;border-radius:11px;background:#fff}
        [data-testid="stAlert"]{border-radius:11px}
        [data-testid="stDataFrame"]{border:1px solid #dce6e0;border-radius:11px;overflow:hidden}
        @media(max-width:700px){.block-container{padding-top:1.2rem;padding-left:1rem;padding-right:1rem}.bdrs-top-banner{min-height:68px;padding:12px 14px}}
        </style>
        """,
        unsafe_allow_html=True,
    )


def dashboard_page() -> None:
    st.title("Dashboard BDRS")
    st.caption("Ringkasan permintaan darah dan ketersediaan komponen.")
    active, stock, near, groups = dashboard_summary()
    c1, c2, c3 = st.columns(3)
    c1.metric("Order aktif", active)
    c2.metric("Total stok tersedia", stock)
    c3.metric("Hampir kedaluwarsa", near, help="Kedaluwarsa dalam 7 hari ke depan")

    left, right = st.columns([1.3, 1])
    with left:
        st.subheader("Stok per golongan darah")
        if groups:
            chart = pd.DataFrame(groups).set_index("golongan")
            chart.index.name = "Golongan darah"
            chart = chart.rename(columns={"jumlah": "Jumlah kantong"})
            st.bar_chart(chart, color="#0f513f", height=300)
        else:
            st.info("Belum ada stok tersedia.")
    with right:
        st.subheader("Peringatan stok minimum")
        threshold = st.number_input("Minimum per golongan + komponen", 1, 20, 2, key="dash_min_stock")
        warnings = stock_minimum_warnings(int(threshold))
        if warnings:
            for warning in warnings:
                st.warning(f"{warning['blood_group']}: {warning['jumlah']} kantong (minimum {int(threshold)})")
        else:
            st.success("Stok golongan yang tercatat berada di atas batas minimum.")

    st.subheader("Order terbaru")
    rows = run_query(
        """SELECT order_code AS 'No. order',patient_name AS Pasien,blood_group AS Golongan,
                  component AS Komponen,quantity AS Jumlah,urgency AS Urgensi,status AS Status,
                  created_at AS 'Waktu dibuat' FROM orders ORDER BY id DESC LIMIT 8"""
    )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    expiring = run_query(
        """SELECT unit_number AS 'No. kantong',blood_group AS Golongan,component AS Komponen,
                  expires_on AS Kedaluwarsa,status AS Status FROM blood_units
           WHERE status IN ('Tersedia','Kedaluwarsa') ORDER BY expires_on LIMIT 8"""
    )
    with st.expander("Lihat daftar kantong mendekati/kedaluwarsa"):
        if expiring:
            st.dataframe(pd.DataFrame(expiring), width="stretch", hide_index=True)
        else:
            st.caption("Tidak ada kantong yang tercatat.")


def orders_page() -> None:
    st.title("Order Darah")
    st.caption("Buat permintaan komponen darah dan periksa progresnya.")
    st.subheader("Buat order")
    with st.form("create_order", clear_on_submit=True):
        col1, col2 = st.columns(2)
        patient = col1.text_input("Nama pasien *")
        mrn = col2.text_input("Nomor rekam medis")
        col3, col4, col5 = st.columns(3)
        group = col3.selectbox("Golongan darah", BLOOD_GROUPS)
        component = col4.selectbox("Komponen", COMPONENTS)
        quantity = col5.number_input("Jumlah kantong", min_value=1, max_value=50, value=1, step=1)
        col6, col7 = st.columns([1, 2])
        urgency = col6.selectbox("Urgensi", ["Biasa", "Cito"])
        indication = col7.text_input("Indikasi klinis *")
        consent = st.checkbox("Informed consent transfusi telah diverifikasi *", value=False)
        submit = st.form_submit_button("Simpan order", type="primary")
    if submit:
        result = show_action_error(
            lambda: create_order(
                patient_name=patient, medical_record_no=mrn, blood_group=group,
                component=component, quantity=int(quantity), urgency=urgency,
                indication=indication, consent=consent, actor=actor_name(),
            )
        )
        if result:
            st.success("Order berhasil dibuat dan sampel awal ditambahkan.")
            st.rerun()

    st.subheader("Daftar order")
    rows = run_query(
        """SELECT id AS ID,order_code AS 'No. order',patient_name AS Pasien,
                  medical_record_no AS 'No. RM',blood_group AS Golongan,component AS Komponen,
                  quantity AS Jumlah,urgency AS Urgensi,indication AS Indikasi,status AS Status,
                  CASE consent WHEN 1 THEN 'Ya' ELSE 'Tidak' END AS Consent,created_at AS 'Waktu dibuat'
           FROM orders ORDER BY id DESC"""
    )
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    active = run_query("SELECT id,order_code,status FROM orders WHERE status NOT IN ('Selesai','Dibatalkan') ORDER BY id DESC")
    if active:
        with st.expander("Batalkan order (dokter)"):
            labels = {f"{r['order_code']} · {r['status']}": r["id"] for r in active}
            with st.form("cancel_order"):
                label = st.selectbox("Pilih order", list(labels))
                reason = st.text_input("Alasan pembatalan *")
                clicked = st.form_submit_button("Batalkan order")
            if clicked:
                if show_action_error(lambda: cancel_order(labels[label], actor_name(), reason)):
                    st.success("Order dibatalkan; unit reservasi diproses sesuai aturan pengembalian.")
                    st.rerun()


def samples_page() -> None:
    st.title("Sampel & Crossmatch")
    st.caption("Verifikasi penerimaan sampel, dokumentasikan hasil pemeriksaan, dan siapkan unit yang kompatibel.")
    samples = run_query(
        """SELECT s.id,s.sample_code AS 'Kode sampel',s.patient_name AS Pasien,o.order_code AS 'No. order',
                  o.blood_group AS 'Golongan order',o.component AS Komponen,o.quantity AS Jumlah,
                  s.status AS Status,s.abo_result AS ABO,s.rhesus_result AS Rh,
                  s.antibody_screen AS 'Skrining antibodi',s.crossmatch_result AS Crossmatch,
                  s.rejection_reason AS 'Alasan penolakan'
           FROM samples s LEFT JOIN orders o ON o.id=s.order_id ORDER BY s.id DESC"""
    )
    st.dataframe(pd.DataFrame(samples), width="stretch", hide_index=True)
    rejected = run_query(
        """SELECT o.id,o.order_code,o.patient_name,o.status FROM orders o
           WHERE o.status='Sampel ditolak' ORDER BY o.id DESC"""
    )
    if rejected:
        with st.expander("Pengambilan ulang setelah sampel ditolak"):
            labels = {f"{row['order_code']} · {row['patient_name']}": row["id"] for row in rejected}
            with st.form("replacement_sample"):
                selected_order = st.selectbox("Order untuk sampel ulang", list(labels))
                clicked = st.form_submit_button("Buat kode sampel ulang")
            if clicked:
                created = []
                if show_action_error(lambda: created.append(create_replacement_sample(labels[selected_order], actor_name()))):
                    st.success(f"Sampel ulang dibuat: {created[0]}")
                    st.rerun()
    pending = run_query(
        "SELECT id,sample_code,patient_name,status FROM samples WHERE status IN ('Menunggu sampel','Diterima') ORDER BY id DESC"
    )
    if not pending:
        st.info("Tidak ada sampel yang menunggu diproses.")
        return
    sample_labels = {f"{r['sample_code']} · {r['patient_name']} · {r['status']}": r["id"] for r in pending}
    selected_label = st.selectbox("Pilih sampel", list(sample_labels), key="sample_focus")
    sample_id = sample_labels[selected_label]
    sample = fetch_one(
        """SELECT s.*,o.id AS order_id,o.order_code,o.blood_group AS order_group,
                  o.component AS order_component,o.quantity AS order_quantity
           FROM samples s LEFT JOIN orders o ON o.id=s.order_id WHERE s.id=?""", (sample_id,)
    )
    if sample["status"] == "Menunggu sampel":
        st.subheader("Keputusan penerimaan")
        with st.form("sample_decision"):
            decision = st.radio("Keputusan", ["Terima sampel", "Tolak sampel"], horizontal=True)
            reason = st.text_input("Alasan penolakan (wajib jika ditolak)")
            clicked = st.form_submit_button("Simpan keputusan", type="primary")
        if clicked:
            accepted = decision == "Terima sampel"
            if show_action_error(lambda: decide_sample(sample_id, accept=accepted, actor=actor_name(), reason=reason)):
                st.success("Sampel diterima." if accepted else "Sampel ditolak; alasan tersimpan di audit.")
                st.rerun()
    else:
        st.info(f"Sampel diterima pada {sample['received_at'] or 'waktu tidak tersedia'}.")

    if sample["status"] == "Diterima":
        st.subheader("Hasil pemeriksaan dan crossmatch")
        if sample["order_id"]:
            st.caption(
                f"Order {sample['order_code']}: {sample['order_group']} · {sample['order_component']} · "
                f"{sample['order_quantity']} kantong"
            )
        available = []
        if sample["order_id"]:
            available = run_query(
                """SELECT unit_number,blood_group,component,expires_on FROM blood_units
                   WHERE status='Tersedia' AND expires_on>=? AND blood_group=? AND component=? ORDER BY expires_on""",
                (date.today().isoformat(), sample["order_group"], sample["order_component"]),
            )
        unit_labels = {
            f"{u['unit_number']} · {u['blood_group']} · {u['component']} · ED {u['expires_on']}": u["unit_number"]
            for u in available
        }
        with st.form("crossmatch_form"):
            col1, col2, col3 = st.columns(3)
            abo = col1.selectbox("Hasil ABO pasien", ["O", "A", "B", "AB"])
            rhesus = col2.selectbox("Hasil Rhesus", ["Positif", "Negatif", "Belum diketahui"])
            screen = col3.selectbox("Skrining antibodi", ["Negatif", "Positif", "Belum selesai"])
            decision = st.radio("Keputusan crossmatch", ["Cocok", "Tidak cocok"], horizontal=True)
            selected_labels = st.multiselect(
                "Kantong kompatibel untuk reservasi",
                list(unit_labels),
                help="Pencocokan awal memakai golongan dan komponen exact-match; verifikasi tetap mengikuti SOP.",
            )
            clicked = st.form_submit_button("Simpan hasil crossmatch", type="primary")
        if clicked:
            units = [unit_labels[label] for label in selected_labels]
            ok = show_action_error(
                lambda: save_crossmatch(
                    sample_id, abo=abo, rhesus=rhesus, antibody_screen=screen,
                    decision=decision, selected_units=units, actor=actor_name(),
                )
            )
            if ok:
                st.success(
                    f"Hasil {decision.lower()} tersimpan. "
                    + (f"{len(units)} kantong direservasi dan siap diserahkan." if decision == "Cocok" else "Order ditahan untuk pemeriksaan lanjutan.")
                )
                st.rerun()


def _status_color(row: pd.Series) -> list[str]:
    days = row.get("Hari tersisa")
    if days is None:
        return [""] * len(row)
    if days < 0:
        color = "background-color:#fee2e2;color:#991b1b"
    elif days <= 7:
        color = "background-color:#fff0d8;color:#854d0e"
    else:
        color = ""
    return [color] * len(row)


def stock_page() -> None:
    st.title("Stok Kantong")
    st.caption("Registrasi dan pemantauan unit darah. Warna merah menandakan kedaluwarsa; jingga berarti ≤7 hari.")
    with st.expander("Registrasi kantong darah", expanded=False):
        with st.form("register_unit", clear_on_submit=True):
            c1, c2, c3 = st.columns(3)
            number = c1.text_input("Nomor kantong *")
            group = c2.selectbox("Golongan darah", BLOOD_GROUPS)
            component = c3.selectbox("Komponen", COMPONENTS)
            c4, c5, c6 = st.columns(3)
            volume = c4.number_input("Volume (ml)", min_value=1, max_value=1000, value=250, step=10)
            expiry = c5.date_input("Tanggal kedaluwarsa", min_value=date.today())
            source = c6.text_input("Asal UTD *", value="UTD PMI")
            donor_code = st.text_input("ID donor tersandi (opsional)", help="Jangan masukkan nama atau data identitas donor.")
            location = st.text_input("Lokasi penyimpanan", value="Lemari BDRS A")
            accepted = st.checkbox("Pemeriksaan penerimaan lulus; unit dapat tersedia", value=True)
            clicked = st.form_submit_button("Registrasikan kantong", type="primary")
        if clicked:
            ok = show_action_error(
                lambda: register_unit(
                    unit_number=number, blood_group=group, component=component,
                    volume_ml=int(volume), expires_on=expiry.isoformat(), source=source,
                    location=location, accepted=accepted, actor=actor_name(), donor_code=donor_code,
                )
            )
            if ok:
                st.success("Kantong teregistrasi dan statusnya tercatat.")
                st.rerun()

    with st.expander("Pengendalian transisi status oleh petugas BDRS"):
        st.caption("Pilihan status dibatasi menurut Diagram 3. Percobaan transisi yang tidak diizinkan ditolak dan dicatat di audit log.")
        units_for_transition = run_query("SELECT unit_number,status FROM blood_units ORDER BY unit_number")
        if units_for_transition:
            labels = {f"{u['unit_number']} · {u['status']}": u for u in units_for_transition}
            selected = st.selectbox("Kantong", list(labels), key="transition_unit")
            selected_unit = labels[selected]
            valid_targets = sorted(ALLOWED_TRANSITIONS.get(selected_unit["status"], set()))
            if valid_targets:
                with st.form("manual_transition"):
                    requested = st.selectbox("Status tujuan yang diizinkan", valid_targets)
                    reason = st.text_input("Alasan perubahan/permintaan *")
                    clicked = st.form_submit_button("Ubah status")
                if clicked:
                    ok = show_action_error(
                        lambda: transition_unit(selected_unit["unit_number"], requested, actor_name(), reason)
                    )
                    if ok:
                        st.success(f"Status {selected_unit['unit_number']} berubah ke {requested}.")
                        st.rerun()
            else:
                st.info(f"Status {selected_unit['status']} adalah status terminal; transisi lanjutan tidak diizinkan.")

    minimum = st.number_input("Batas stok minimum per golongan darah", 1, 20, 2, key="stock_minimum")
    warnings = stock_minimum_warnings(int(minimum))
    if warnings:
        with st.container(border=True):
            st.warning("Peringatan stok minimum")
            st.write(" · ".join(f"{w['blood_group']}: {w['jumlah']} (min. {int(minimum)})" for w in warnings))

    rows = run_query(
        """SELECT unit_number,blood_group,component,volume_ml,expires_on,source,donor_code,status,location
           FROM blood_units ORDER BY expires_on,unit_number"""
    )
    groups = sorted({row["blood_group"] for row in rows})
    components_list = sorted({row["component"] for row in rows})
    statuses = sorted({row["status"] for row in rows})
    f1, f2, f3 = st.columns(3)
    group_filter = f1.selectbox("Filter golongan", ["Semua", *groups])
    component_filter = f2.selectbox("Filter komponen", ["Semua", *components_list])
    status_filter = f3.selectbox("Filter status", ["Semua", *statuses])
    filtered = []
    for row in rows:
        if group_filter != "Semua" and row["blood_group"] != group_filter:
            continue
        if component_filter != "Semua" and row["component"] != component_filter:
            continue
        if status_filter != "Semua" and row["status"] != status_filter:
            continue
        expires = date.fromisoformat(row["expires_on"])
        filtered.append({
            "No. kantong": row["unit_number"], "Golongan": row["blood_group"],
            "Komponen": row["component"], "Volume (ml)": row["volume_ml"],
            "Kedaluwarsa": row["expires_on"], "Hari tersisa": (expires-date.today()).days,
            "Asal UTD": row["source"], "ID donor tersandi": row["donor_code"],
            "Lokasi": row["location"], "Status": row["status"],
        })
    st.dataframe(pd.DataFrame(filtered).style.apply(_status_color, axis=1), width="stretch", hide_index=True)


def _vital_inputs(prefix: str) -> dict:
    col1, col2, col3, col4, col5 = st.columns(5)
    return {
        "tekanan_darah": col1.text_input("Tekanan darah", "120/80", key=f"{prefix}_bp"),
        "nadi_per_menit": col2.number_input("Nadi/menit", 0, 250, 80, key=f"{prefix}_hr"),
        "suhu_c": col3.number_input("Suhu °C", 30.0, 45.0, 36.5, step=0.1, key=f"{prefix}_temp"),
        "respirasi_per_menit": col4.number_input("Respirasi/menit", 0, 80, 18, key=f"{prefix}_rr"),
        "spo2_persen": col5.number_input("SpO₂ %", 0, 100, 98, key=f"{prefix}_spo2"),
    }


def handover_page() -> None:
    st.title("Serah Terima & Transfusi")
    st.caption("Catat verifikasi dua petugas, monitoring, penyelesaian, dan tindak lanjut reaksi.")
    ready = run_query(
        """SELECT o.id,o.order_code,o.patient_name,o.blood_group,o.component,o.quantity,
                  bu.unit_number,bu.status AS unit_status
           FROM orders o JOIN order_units ou ON ou.order_id=o.id
           JOIN (SELECT unit_number,MAX(id) AS latest_id FROM order_units GROUP BY unit_number) current_link
             ON current_link.latest_id=ou.id
           JOIN blood_units bu ON bu.unit_number=ou.unit_number
           WHERE bu.status='Siap Diserahkan' ORDER BY o.id,bu.expires_on"""
    )
    if ready:
        order_labels = {
            f"{r['order_code']} · {r['patient_name']} ({r['blood_group']} {r['component']})": r["id"]
            for r in ready
        }
        selected_order = st.selectbox("Pilih order siap diserahkan", list(order_labels))
        order_id = order_labels[selected_order]
        units = [r for r in ready if r["id"] == order_id]
        unit_labels = {f"{u['unit_number']} · {u['unit_status']}": u["unit_number"] for u in units}
        st.subheader("Serah terima")
        with st.form("handover_form"):
            unit_label = st.selectbox("Scan/pilih nomor kantong", list(unit_labels))
            st.markdown("**Verifikasi pasien dan kantong oleh dua petugas**")
            c1, c2 = st.columns(2)
            verifier1 = c1.text_input("Petugas pertama", value=actor_name())
            verifier2 = c2.text_input("Petugas kedua")
            st.caption("Tanda vital sebelum transfusi")
            vitals = _vital_inputs("before")
            clicked = st.form_submit_button("Verifikasi & serahkan", type="primary")
        if clicked:
            if show_action_error(lambda: handover_unit(unit_labels[unit_label], verifier1, verifier2, vitals)):
                st.success("Verifikasi dua petugas dan serah terima tercatat.")
                st.rerun()
    else:
        st.info("Belum ada kantong berstatus Siap Diserahkan. Selesaikan crossmatch terlebih dahulu.")

    active = run_query(
        """SELECT te.id AS event_id,te.order_id,te.unit_number,te.verified_by_1,te.verified_by_2,
                  te.started_at,te.vital_signs,o.order_code,o.patient_name,bu.status
           FROM transfusion_events te JOIN orders o ON o.id=te.order_id
           JOIN blood_units bu ON bu.unit_number=te.unit_number
           WHERE te.completed_at IS NULL AND bu.status IN ('Diserahkan','Ditransfusikan')
           ORDER BY te.id DESC"""
    )
    if active:
        st.subheader("Proses berjalan")
        for event in active:
            with st.container(border=True):
                st.markdown(
                    f"**{event['order_code']} · {event['patient_name']} · {event['unit_number']}**  "
                    f"— status kantong: `{event['status']}`"
                )
                st.caption(f"Verifikasi: {event['verified_by_1']} + {event['verified_by_2']}")
                if event["status"] == "Diserahkan":
                    with st.form(f"start_{event['event_id']}"):
                        st.caption("Catat tanda vital pada 15 menit pertama")
                        vitals = _vital_inputs(f"15m_{event['event_id']}")
                        start = st.form_submit_button("Mulai transfusi / simpan monitoring 15 menit", type="primary")
                    if start:
                        if show_action_error(lambda: begin_transfusion(event["unit_number"], actor_name(), vitals)):
                            st.success("Transfusi dan monitoring 15 menit tercatat.")
                            st.rerun()
                    with st.form(f"return_undelivered_{event['event_id']}"):
                        st.caption("Jika unit belum digunakan, dokumentasikan evaluasi pengembalian.")
                        safe = st.checkbox("Unit masih dalam batas waktu dan kondisi penyimpanan baik", key=f"safe_{event['event_id']}")
                        return_reason = st.text_input("Hasil evaluasi/pengembalian", key=f"return_reason_{event['event_id']}")
                        return_clicked = st.form_submit_button("Kembalikan unit sebelum transfusi")
                    if return_clicked:
                        if show_action_error(lambda: return_undelivered(
                            event["unit_number"], actor_name(), safe_to_return=safe, reason=return_reason
                        )):
                            st.success("Pengembalian unit tercatat.")
                            st.rerun()
                elif event["status"] == "Ditransfusikan":
                    with st.form(f"finish_{event['event_id']}"):
                        st.caption("Tanda vital sesudah transfusi")
                        vitals = _vital_inputs(f"after_{event['event_id']}")
                        outcome = st.selectbox(
                            "Hasil transfusi",
                            ["Selesai", "Sisa dikembalikan", "Sisa dimusnahkan"],
                            key=f"outcome_{event['event_id']}",
                        )
                        note = st.text_input("Catatan hasil/sisa kantong", key=f"finish_note_{event['event_id']}")
                        finish = st.form_submit_button("Simpan hasil transfusi", type="primary")
                    if finish:
                        if show_action_error(lambda: complete_transfusion(
                            event["unit_number"], actor_name(), vitals, outcome, note
                        )):
                            st.success("Hasil transfusi dan tanda vital sesudah tersimpan.")
                            st.rerun()
                with st.form(f"reaction_{event['event_id']}"):
                    reaction = st.text_input("Uraian dugaan reaksi transfusi", key=f"reaction_text_{event['event_id']}")
                    report = st.form_submit_button("Laporkan reaksi transfusi", type="secondary")
                if report:
                    if show_action_error(lambda: report_reaction(event["unit_number"], actor_name(), reaction)):
                        st.warning("Transfusi dihentikan; kantong dikarantina dan dicatat untuk hemovigilans.")
                        st.rerun()

    closed = run_query(
        """SELECT te.unit_number,o.order_code,o.patient_name,te.started_at,te.completed_at,
                  te.verified_by_1,te.verified_by_2,te.vital_signs,te.reaction,bu.status
           FROM transfusion_events te JOIN orders o ON o.id=te.order_id
           JOIN blood_units bu ON bu.unit_number=te.unit_number
           WHERE te.completed_at IS NOT NULL ORDER BY te.id DESC LIMIT 20"""
    )
    with st.expander("Riwayat serah terima dan transfusi"):
        if closed:
            st.dataframe(pd.DataFrame(closed), width="stretch", hide_index=True)
        else:
            st.caption("Belum ada proses yang ditutup.")


def tracking_page() -> None:
    st.title("Blood Tracking")
    st.caption("Telusuri rantai unit, donor tersandi, order, pasien, dan perubahan status.")
    if st.session_state.get("role") == "Petugas BDRS":
        with st.expander("Recall donor dan blokir unit terkait"):
            st.warning("Recall akan mengarantina atau menarik semua unit donor yang ditemukan. Unit yang sudah selesai tetap masuk daftar penelusuran.")
            with st.form("donor_recall"):
                recall_code = st.text_input("ID donor tersandi *")
                recall_reason = st.text_input("Pemicu/alasan recall *")
                recall_clicked = st.form_submit_button("Mulai recall dan blokir unit", type="primary")
            if recall_clicked:
                result: list[dict] = []
                if show_action_error(lambda: result.append(
                    recall_donor_units(recall_code, recall_reason, actor_name())
                )):
                    recall = result[0]
                    st.success(
                        f"Recall {recall['recall_id']} tercatat: {len(recall['units'])} unit ditelusuri, "
                        f"{len(recall['orders'])} order/pasien terkait."
                    )
                    if recall["orders"]:
                        st.dataframe(pd.DataFrame(recall["orders"]), width="stretch", hide_index=True)
    mode = st.radio("Cari berdasarkan", ["Nomor kantong", "ID donor tersandi", "Nama pasien"], horizontal=True)
    term = st.text_input("Cari/scan", placeholder="Contoh: BD-26001")
    if not term.strip():
        st.info("Masukkan nomor kantong, ID donor tersandi, atau nama pasien.")
        return
    if mode == "Nomor kantong":
        unit = fetch_one("SELECT * FROM blood_units WHERE unit_number=? COLLATE NOCASE", (term.strip(),))
        matches = [unit] if unit else []
    elif mode == "ID donor tersandi":
        matches = run_query(
            "SELECT * FROM blood_units WHERE donor_code=? COLLATE NOCASE ORDER BY unit_number", (term.strip(),)
        )
    else:
        matches = run_query(
            """SELECT bu.*,o.patient_name AS matched_patient,o.order_code AS matched_order
               FROM order_units ou JOIN orders o ON o.id=ou.order_id
               JOIN blood_units bu ON bu.unit_number=ou.unit_number
               WHERE o.patient_name LIKE ? COLLATE NOCASE OR o.medical_record_no LIKE ? COLLATE NOCASE
               ORDER BY ou.id DESC""", (f"%{term.strip()}%", f"%{term.strip()}%")
        )
    if not matches:
        st.warning("Nomor kantong tidak ditemukan.")
        return
    if mode == "ID donor tersandi":
        st.success(f"Ditemukan {len(matches)} komponen dari ID donor tersandi **{term.strip()}**.")
        recipient_rows = run_query(
            """SELECT DISTINCT o.patient_name AS Pasien,o.medical_record_no AS 'No. RM',
                      o.order_code AS Order,ou.unit_number AS Kantong,bu.status AS 'Status kantong'
               FROM order_units ou JOIN orders o ON o.id=ou.order_id
               JOIN blood_units bu ON bu.unit_number=ou.unit_number
               WHERE bu.donor_code=? COLLATE NOCASE ORDER BY o.patient_name""", (term.strip(),)
        )
        if recipient_rows:
            st.markdown("**Pasien/order yang pernah tertaut ke komponen donor ini**")
            st.dataframe(pd.DataFrame(recipient_rows), width="stretch", hide_index=True)
    match_labels = {
        f"{row['unit_number']} · {row['blood_group']} · {row['component']} · {row['status']}"
        + (f" · {row.get('matched_patient')}" if row.get("matched_patient") else ""): row
        for row in matches
    }
    selected_match = st.selectbox("Pilih komponen untuk melihat timeline", list(match_labels))
    unit = match_labels[selected_match]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Status saat ini", unit["status"])
    c2.metric("Golongan", unit["blood_group"])
    c3.metric("Komponen", unit["component"])
    c4.metric("Kedaluwarsa", unit["expires_on"])
    st.write(
        f"**Asal:** {unit['source']} · **ID donor tersandi:** {unit.get('donor_code') or 'Belum dicatat'} · "
        f"**Lokasi:** {unit['location'] or 'Tidak tercatat'} · **Volume:** {unit['volume_ml'] or '-'} ml"
    )
    linked = fetch_one(
        """SELECT o.order_code,o.patient_name,o.medical_record_no,o.status
           FROM order_units ou JOIN orders o ON o.id=ou.order_id WHERE ou.unit_number=?
           ORDER BY ou.id DESC LIMIT 1""", (unit["unit_number"],)
    )
    if linked:
        st.info(f"Tertaut ke order **{linked['order_code']}**, pasien **{linked['patient_name']}** · status order: {linked['status']}")
    events = run_query(
        """SELECT te.*,o.order_code,o.patient_name FROM transfusion_events te
           JOIN orders o ON o.id=te.order_id WHERE te.unit_number=? ORDER BY te.id""",
        (unit["unit_number"],),
    )
    if events:
        with st.expander("Detail serah terima, tanda vital, dan reaksi"):
            for event in events:
                st.markdown(
                    f"**{event['order_code']} · {event['patient_name']}** · "
                    f"{event['started_at'] or 'Belum dimulai'} → {event['completed_at'] or 'Berjalan'}"
                )
                st.caption(f"Verifikasi dua petugas: {event['verified_by_1']} + {event['verified_by_2']}")
                if event["vital_signs"]:
                    st.json(json.loads(event["vital_signs"]))
                if event["reaction"]:
                    st.warning(f"Catatan/reaksi: {event['reaction']}")
    st.subheader("Timeline status kantong")
    history = history_for_unit(unit["unit_number"])
    if not history:
        st.caption("Belum ada riwayat status.")
    else:
        for row in reversed(history):
            state = f"{row['old_status'] or 'Awal'} → {row['new_status']}"
            icon = "🚫" if row["outcome"] == "DITOLAK" else "🩸"
            st.markdown(f"{icon} **{state}** · {row['event_time']}  \nPetugas: {row['actor']} · {row['reason']}")
            if row["order_code"]:
                st.caption(f"Order {row['order_code']} · Pasien {row['patient_name'] or '-'}")


def audit_page() -> None:
    st.title("Audit Log")
    st.caption("Riwayat perubahan status dan tindakan; catatan audit tidak dihapus oleh aplikasi.")
    types = run_query("SELECT DISTINCT entity_type FROM audit_log ORDER BY entity_type")
    options = ["Semua", *[row["entity_type"] for row in types]]
    selected = st.selectbox("Filter entitas", options)
    sql = """SELECT event_time AS Waktu,actor AS Petugas,entity_type AS Entitas,entity_id AS ID,
                    old_status AS 'Status lama',new_status AS 'Status baru',details AS Alasan
             FROM audit_log"""
    params: tuple = ()
    if selected != "Semua":
        sql += " WHERE entity_type=?"
        params = (selected,)
    sql += " ORDER BY id DESC LIMIT 1000"
    rows = run_query(sql, params)
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    rejected = sum(1 for r in rows if r["Entitas"] == "invalid_transition")
    if rejected:
        st.warning(f"{rejected} percobaan transisi terlarang tercatat pada hasil filter ini.")


def flow_page() -> None:
    st.title("Alur Sistem")
    st.caption("Sembilan diagram proses diambil langsung dari flowchart_bdrs.md.")
    diagrams = list_diagrams()
    if not diagrams:
        st.error("Diagram Mermaid tidak ditemukan. Pastikan flowchart_bdrs.md tersedia di folder aplikasi.")
        return
    selected = st.selectbox("Pilih diagram", diagrams, format_func=lambda item: item["title"])
    st.subheader(selected["title"])
    st.write(selected["purpose"])
    mermaid_html = f"""<!doctype html><html><head><meta charset="utf-8">
      <script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>
      <style>body{{font-family:system-ui,sans-serif;margin:0;padding:10px;background:white}}.mermaid{{min-width:900px}}</style>
      <script>mermaid.initialize({{startOnLoad:true,securityLevel:'loose',theme:'default'}});</script>
      </head><body><pre class="mermaid">{html.escape(selected['chart'])}</pre></body></html>"""
    st.iframe(mermaid_html, height=850, alt=f"Diagram {selected['title']}")
    with st.expander("Lihat sumber Mermaid"):
        st.code(selected["chart"], language="mermaid")


def main() -> None:
    init_db(seed=True)
    add_styles()
    user = st.session_state.get("current_user")
    if not user:
        login_page()
        return

    now = time.time()
    last_activity = st.session_state.get("last_activity", now)
    if now - last_activity > 30 * 60:
        st.session_state.pop("current_user", None)
        st.session_state.pop("last_activity", None)
        st.warning("Sesi berakhir setelah 30 menit tidak aktif. Silakan masuk kembali.")
        login_page()
        return
    st.session_state.last_activity = now

    if user.get("must_change_password"):
        if password_change_panel(forced=True):
            st.rerun()
        return

    with st.sidebar:
        st.markdown("## SIMRS - Modul BDRS")
        st.caption("Bank Darah Rumah Sakit")
        st.markdown(f"**{user['display_name']}**")
        st.caption(f"{user['role']} · {user['username']}")
        if st.button("Keluar", width="stretch"):
            st.session_state.pop("current_user", None)
            st.session_state.pop("last_activity", None)
            st.rerun()
        with st.expander("Ganti password"):
            password_change_panel()
        st.divider()
        st.caption("MENU UTAMA")
        page = st.radio(
            "Navigasi",
            ROLE_PAGES[user["role"]],
            format_func=lambda item: f"{PAGE_ICONS.get(item, '•')}   {item}",
            label_visibility="collapsed",
        )
        st.divider()
        st.caption(f"Peran aktif: **{user['role']}**")

    show_banner()
    page_handlers = {
        "Dashboard": dashboard_page,
        "Order Darah": orders_page,
        "Sampel & Crossmatch": samples_page,
        "Stok Kantong": stock_page,
        "Serah Terima & Transfusi": handover_page,
        "Blood Tracking": tracking_page,
        "Audit Log": audit_page,
        "Alur Sistem": flow_page,
    }
    page_handlers[page]()
    st.caption(f"Database lokal: `{DB_PATH.name}`")


main()

