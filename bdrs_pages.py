"""Halaman-halaman SIMRS BDRS. Setiap tombol aksi hanya tampil bila peran berwenang;
backend (bdrs_store) tetap memeriksa ulang hak akses dan aturan alur kerja."""
from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pandas as pd
import streamlit as st

import bdrs_store as S
import bdrs_ui as U
from bdrs_ui import chip, esc, fmt_date, fmt_dt, md


def _me() -> dict[str, Any]:
    return U.user()


def _li(main: str, sub: str = "", right: str = "") -> str:
    return (f'<div class="li"><div><div class="li-main">{main}</div><div class="li-sub">{sub}</div></div>'
            f'<div style="text-align:right">{right}</div></div>')


def _unit_label(unit: dict[str, Any]) -> str:
    return f'{unit["unit_id"]} · {unit["abo"]}{unit["rhesus"]} {unit["component"]} · ED {fmt_date(unit["expiry_date"])}'


REQUEST_SQL = """SELECT r.*, p.name AS patient_name, p.mrn, p.birth_date, p.abo_history, p.rh_history
                 FROM blood_requests r JOIN patients p ON p.id = r.patient_id"""


def _requests(actor: dict, where: str = "", params: tuple = ()) -> list[dict[str, Any]]:
    clauses, values = [], list(params)
    if where:
        clauses.append(where)
    unit = U.ward_unit(actor)
    if unit:
        clauses.append("r.service_unit = ?")
        values.append(unit)
    sql = REQUEST_SQL + (" WHERE " + " AND ".join(clauses) if clauses else "")
    sql += (" ORDER BY CASE WHEN r.status IN ('Selesai','Ditolak','Dibatalkan') THEN 1 ELSE 0 END,"
            " CASE r.priority WHEN 'CITO' THEN 0 ELSE 1 END, r.created_at DESC")
    return S.fetch_all(sql, values)


def _request(request_id: str) -> dict[str, Any] | None:
    return S.fetch_one(REQUEST_SQL + " WHERE r.id = ?", (request_id,))


# ==========================================================================
# DASHBOARD
# ==========================================================================
def page_dashboard() -> None:
    me = _me()
    if me["role"] in S.WARD_ROLES:
        _dashboard_ward(me)
    elif me["role"] == S.ROLE_PMI:
        _dashboard_pmi(me)
    else:
        _dashboard_bdrs(me)


def _stock_tiles() -> None:
    threshold = S.get_settings()["low_stock_threshold"]
    tiles = []
    for group, count in S.stock_by_group().items():
        level = S.stock_level(count, threshold)
        css = {"Habis": "out", "Menipis": "low"}.get(level, "")
        tiles.append(f'<div class="grp {css}"><span class="grp-count">{count}</span><span class="grp-name">{group}</span>'
                     f'<div class="grp-foot">{chip(level)} &nbsp;kantong tersedia</div></div>')
    md(f'<div class="grp-grid">{"".join(tiles)}</div>')


def _dashboard_bdrs(me: dict) -> None:
    U.page_title("Dashboard stok darah", f"Kondisi real-time · diperbarui {fmt_dt(S.now())}", "Utama")
    k = S.dashboard_kpis()
    settings = S.get_settings()
    U.kpi_row([
        ("Stok tersedia", k["stok_tersedia"], "kantong layak & belum kedaluwarsa", "green"),
        ("Darah masuk hari ini", k["masuk_hari_ini"], "kantong diterima", "blue"),
        ("Darah keluar hari ini", k["keluar_hari_ini"], "kantong didistribusikan", "violet"),
        ("Permintaan menunggu", k["permintaan_menunggu"], f'{k["permintaan_diproses"]} sedang diproses', "amber"),
        ("Mendekati kedaluwarsa", k["mendekati_kedaluwarsa"], f'≤ {settings["near_expiry_days"]} hari', "orange"),
        ("Karantina", k["menunggu_pemeriksaan"], "menunggu pemeriksaan", "red"),
    ])
    if k["kedaluwarsa_aktif"]:
        st.write("")
        U.banner(f'<b>{k["kedaluwarsa_aktif"]} kantong kedaluwarsa</b> masih tercatat di penyimpanan. Kantong ini '
                 f'otomatis diblokir dari distribusi — ajukan pemusnahan.', "red")
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with U.panel("stok", "Stok per golongan & komponen", "Hanya kantong Tersedia, belum kedaluwarsa, dan tidak terkena recall"):
            _stock_tiles()
            st.write("")
            frame = pd.DataFrame(S.stock_matrix())
            st.dataframe(frame, hide_index=True, column_config={
                code: st.column_config.NumberColumn(code, help=S.COMPONENTS[code]) for code in S.COMPONENTS})
    with right:
        with U.panel("inout", "Darah masuk & keluar", "7 hari terakhir (kantong)"):
            frame = pd.DataFrame(S.inout_last_days(7))
            frame["Tanggal"] = pd.to_datetime(frame["Tanggal"])
            st.bar_chart(frame, x="Tanggal", y=["Masuk", "Keluar"], color=["#B3122E", "#9AA0A8"], stack=False,
                         height=250, x_label="", y_label="Kantong")
        with U.panel("komposisi", "Komposisi status kantong", "Seluruh kantong yang pernah tercatat"):
            composition = S.status_composition()
            total = max(sum(composition.values()), 1)
            md("".join(
                _li(chip(status), "", f"<b>{count}</b>")
                + f'<div class="bar"><span style="width:{count * 100 / total:.0f}%"></span></div>'
                for status, count in composition.items()))
    a, b, c = st.columns(3)
    with a:
        with U.panel("exp", "Mendekati / sudah kedaluwarsa", "Prioritaskan pemakaian atau ajukan pemusnahan"):
            rows = S.expiring_units(8)
            if not rows:
                st.caption("Tidak ada kantong mendekati kedaluwarsa.")
            md("".join(_li(esc(_unit_label(row)), f'{esc(row["location"])} · {chip(row["status"])}',
                           chip(U.days_text(row["expiry_date"]), "red" if S.is_expired(row) else "amber"))
                       for row in rows))
    with b:
        with U.panel("lama", "Tersimpan lama (FEFO)",
                     f'Umur simpan terpakai ≥ {settings["shelf_life_warning_pct"]}% — pakai lebih dulu'):
            rows = S.long_storage_units(8)
            if not rows:
                st.caption("Tidak ada kantong yang tersimpan lama.")
            md("".join(_li(esc(_unit_label(row)), f'disimpan {row["stored_days"]} hari · {esc(row["location"])}',
                           f'<b>{row["used_pct"]}%</b><div class="bar" style="width:70px"><span style="width:{row["used_pct"]}%"></span></div>')
                       for row in rows))
    with c:
        with U.panel("akt", "Aktivitas terbaru", "Jejak kantong dari seluruh unit"):
            md("".join(_li(f'{esc(row["action"])}', f'{esc(row["unit_id"])} · {esc(row["actor"])}',
                           f'<span class="li-sub">{U.fmt_time(row["at"])}</span>')
                       for row in S.recent_activity(8)))


def _dashboard_ward(me: dict) -> None:
    unit = me["service_unit"]
    U.page_title(f"Dashboard {unit}", f"{me['role']} · ringkasan permintaan dan kantong di ruangan", "Utama")
    requests = _requests(me)
    count = lambda *statuses: sum(1 for row in requests if row["status"] in statuses)  # noqa: E731
    at_ward = S.fetch_all(
        """SELECT u.*, d.issued_at, d.request_id FROM blood_units u JOIN distributions d ON d.unit_id = u.unit_id
           AND d.outcome = 'Dikeluarkan' WHERE u.status = ? AND d.service_unit = ?""", (S.DIKELUARKAN, unit))
    running = S.fetch_one(
        """SELECT COUNT(*) AS n FROM transfusions t JOIN distributions d ON d.unit_id = t.unit_id
           WHERE t.status = 'Berjalan' AND d.service_unit = ?""", (unit,))["n"]
    U.kpi_row([
        ("Menunggu verifikasi", count(S.REQ_MENUNGGU), "permintaan unit ini", "amber"),
        ("Diproses BDRS", count(S.REQ_DISETUJUI), "crossmatch / sampel", "blue"),
        ("Siap diambil", count(S.REQ_SIAP), "ambil ke BDRS", "violet"),
        ("Kantong di ruangan", len(at_ward), f"{running} transfusi berjalan", "red"),
    ])
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with U.panel("wreq", "Permintaan aktif unit ini"):
            active = [row for row in requests if row["status"] not in S.REQ_CLOSED]
            if not active:
                st.caption("Tidak ada permintaan aktif.")
            md("".join(_li(f'{esc(row["id"])} · {esc(row["patient_name"])}',
                           f'{esc(row["abo"])}{esc(row["rhesus"])} {esc(row["component"])} × {row["quantity"]} · sampel: {esc(row["sample_status"])}',
                           chip(row["status"]) + (" " + chip("CITO") if row["priority"] == "CITO" else ""))
                       for row in active[:10]))
            cols = st.columns(3)
            if S.can(me, "request.create") and cols[0].button("Buat permintaan", icon=":material/add:", type="primary"):
                st.session_state["open_create_request"] = True
                U.go("permintaan")
            if cols[1].button("Semua permintaan", icon=":material/list:"):
                U.go("permintaan")
            if U.has_page("transfusi") and cols[2].button("Serah terima & transfusi", icon=":material/bloodtype:"):
                U.go("transfusi")
    with right:
        with U.panel("wstok", "Ketersediaan stok BDRS", "Informasi saja — alokasi tetap melalui crossmatch"):
            _stock_tiles()
        with U.panel("wnotif", "Pemberitahuan terbaru"):
            rows = S.notifications_for(me, limit=6)
            if not rows:
                st.caption("Belum ada pemberitahuan.")
            md("".join(_li(esc(row["title"]), esc(row["body"] or ""), f'<span class="li-sub">{U.fmt_time(row["created_at"])}</span>')
                       for row in rows))


def _dashboard_pmi(me: dict) -> None:
    supplier = me["service_unit"]
    U.page_title(f"Dashboard {supplier}", "Layanan UTD PMI untuk BDRS rumah sakit", "Utama")
    one = lambda sql, *p: S.fetch_one(sql, (supplier, *p))["n"]  # noqa: E731
    U.kpi_row([
        ("Permintaan stok baru", one("SELECT COUNT(*) AS n FROM supply_requests WHERE supplier = ? AND status = 'Menunggu UTD'"),
         "menunggu tanggapan", "amber"),
        ("Perlu dikirim", one("SELECT COUNT(*) AS n FROM supply_requests WHERE supplier = ? AND status = 'Diproses UTD'"),
         "sudah diterima, belum ada manifest", "blue"),
        ("Dalam pengiriman", one("SELECT COUNT(*) AS n FROM manifests WHERE supplier = ? AND status = 'Dalam pengiriman'"),
         "manifest belum diterima RS", "violet"),
        ("Retur menunggu", one("SELECT COUNT(*) AS n FROM returns_to_utd WHERE supplier = ? AND status = 'Menunggu persetujuan UTD'"),
         "perlu keputusan", "red"),
    ])
    st.write("")
    left, right = st.columns(2)
    with left:
        with U.panel("psr", "Permintaan stok terbaru dari BDRS"):
            rows = S.fetch_all("SELECT * FROM supply_requests WHERE supplier = ? ORDER BY created_at DESC LIMIT 8", (supplier,))
            md("".join(_li(f'{esc(row["id"])} · {esc(row["abo"])}{esc(row["rhesus"])} {esc(row["component"])} × {row["quantity"]}',
                           f'{U.fmt_time(row["created_at"])} · {esc(row["created_by"])}',
                           chip(row["status"]) + (" " + chip("CITO") if row["priority"] == "CITO" else ""))
                       for row in rows) or "<span class='li-sub'>Belum ada.</span>")
            if st.button("Tanggapi permintaan stok", icon=":material/inbox:"):
                U.go("pmi_permintaan")
    with right:
        with U.panel("pmf", "Manifest pengiriman"):
            rows = S.fetch_all(
                """SELECT m.*, (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id) AS n FROM manifests m
                   WHERE supplier = ? ORDER BY sent_at DESC LIMIT 8""", (supplier,))
            md("".join(_li(f'{esc(row["id"])} · {row["n"]} kantong', f'{U.fmt_time(row["sent_at"])} · {esc(row["courier"])}',
                           chip(row["status"])) for row in rows) or "<span class='li-sub'>Belum ada.</span>")
            if st.button("Input manifest baru", icon=":material/local_shipping:"):
                U.go("pmi_manifest")


# ==========================================================================
# NOTIFIKASI
# ==========================================================================
def page_notifikasi() -> None:
    me = _me()
    U.page_title("Notifikasi", "Peringatan otomatis (stok, kedaluwarsa, karantina) dan pemberitahuan transaksi", "Utama")
    rows = S.notifications_for(me, limit=300)
    kinds = sorted({row["kind"] for row in rows})
    top = st.columns([4, 1])
    with top[0]:
        kind = st.pills("Jenis", ["Semua", "Belum dibaca", *kinds], default="Semua", label_visibility="collapsed")
    if top[1].button("Tandai semua dibaca", icon=":material/done_all:", width="stretch"):
        S.mark_read(me)
        st.rerun()
    if kind == "Belum dibaca":
        rows = [row for row in rows if not row["read_at"]]
    elif kind and kind != "Semua":
        rows = [row for row in rows if row["kind"] == kind]
    with U.panel("notif_list"):
        if not rows:
            st.caption("Tidak ada notifikasi.")
        for row in rows[:120]:
            cols = st.columns([7, 1.2], vertical_alignment="center")
            unread = "" if row["read_at"] else " unread"
            cols[0].markdown(
                f'<div class="notif{unread}"><div class="li-main">{esc(row["title"])}</div>'
                f'<div class="li-sub">{chip(row["kind"], "gray")} {esc(row["body"] or "")} · {U.fmt_time(row["created_at"])}</div></div>',
                unsafe_allow_html=True)
            if row["page"] and U.has_page(row["page"]):
                if cols[1].button("Buka", key=f"nb_{row['id']}", width="stretch"):
                    open_notification(me, row)


def open_notification(me: dict, row: dict) -> None:
    S.mark_read(me, [row["id"]])
    ref = row.get("ref") or ""
    if ref.startswith("REQ-"):
        st.session_state["focus_request"] = ref
    if ref.startswith("BD-"):
        st.session_state["track_query"] = ref
    U.go(row["page"])


# ==========================================================================
# PENERIMAAN
# ==========================================================================
def page_penerimaan() -> None:
    me = _me()
    U.page_title("Penerimaan darah",
                 "Input banyak kantong sekaligus — setiap kantong otomatis mendapat ID unit & QR, status awal Karantina",
                 "Operasional")
    pending = S.fetch_all(
        """SELECT m.*, (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id) AS n FROM manifests m
           WHERE status = 'Dalam pengiriman' ORDER BY sent_at""")
    tabs = st.tabs(["Input penerimaan (batch)", f"Kiriman UTD ({len(pending)})", "Riwayat penerimaan"])
    with tabs[0]:
        _receive_batch(me)
    with tabs[1]:
        _receive_manifests(me, pending)
    with tabs[2]:
        rows = S.build_report(S.REPORT_TYPES[1], S.today() - timedelta(days=14), S.today())
        st.caption("14 hari terakhir")
        U.table(list(reversed(rows)), {key: key for key in (rows[0] if rows else {})}, key="recv_hist")


def _receive_batch(me: dict) -> None:
    last = st.session_state.get("last_received")
    if last:
        units = S.fetch_all(f"SELECT * FROM blood_units WHERE unit_id IN ({','.join('?' * len(last))}) ORDER BY unit_id", last)
        with U.panel("recv_done", f"{len(units)} kantong tercatat — status Karantina",
                     "Tempel label QR pada setiap kantong, lalu lakukan pemeriksaan sebelum masuk stok"):
            U.qr_grid(units)
            st.write("")
            cols = st.columns([1.3, 1.3, 1, 3])
            cols[0].download_button("Unduh lembar label (HTML)", U.label_sheet_html(units), "label_qr_kantong.html",
                                    "text/html", icon=":material/print:")
            if cols[1].button("Periksa sekarang", icon=":material/fact_check:", type="primary"):
                st.session_state.pop("last_received", None)
                U.go("pemeriksaan")
            if cols[2].button("Tutup"):
                st.session_state.pop("last_received", None)
                st.rerun()
        return
    allowed = S.can(me, "unit.receive")
    if not allowed:
        U.banner("Peran Anda hanya dapat melihat data penerimaan.", "blue")
    with U.panel("recv_form", "Formulir penerimaan", "Satu formulir untuk banyak kantong dengan golongan, komponen, dan kedaluwarsa yang sama"):
        c = st.columns(3)
        supplier = c[0].selectbox("Sumber / asal", S.SUPPLIERS)
        component = c[1].selectbox("Komponen", list(S.COMPONENTS), index=1,
                                   format_func=lambda code: f"{code} — {S.COMPONENTS[code]}")
        volume = c[2].number_input("Volume per kantong (mL)", 1, 1000, S.VOLUME[component], key=f"vol_{component}")
        c = st.columns(3)
        abo = c[0].selectbox("Golongan ABO", S.ABO_GROUPS)
        rhesus = c[1].selectbox("Rhesus", S.RHESUS, format_func=lambda r: "Positif (+)" if r == "+" else "Negatif (−)")
        default_temp = {"TC": 22.0, "FFP": -30.0, "Cryo": -30.0}.get(component, 4.0)
        temperature = c[2].number_input("Suhu saat diterima (°C)", -40.0, 30.0, default_temp, step=0.5, key=f"tmp_{component}")
        c = st.columns(3)
        collection = c[0].date_input("Tanggal pengambilan darah", S.today() - timedelta(days=1), max_value=S.today(),
                                     format="DD/MM/YYYY")
        received = c[1].date_input("Tanggal diterima", S.today(), max_value=S.today(), format="DD/MM/YYYY")
        expiry = c[2].date_input("Tanggal kedaluwarsa (sesuai label)",
                                 collection + timedelta(days=S.SHELF_LIFE_DAYS[component]),
                                 key=f"exp_{component}_{collection}", format="DD/MM/YYYY")
        mode = st.segmented_control("Nomor kantong", ["Tempel / scan daftar", "Nomor berurutan"],
                                    default="Tempel / scan daftar") or "Tempel / scan daftar"
        if mode == "Tempel / scan daftar":
            text = st.text_area("Nomor kantong (satu per baris — scanner barcode label UTD bisa langsung dipakai)",
                                height=130, placeholder="K880101\nK880102\nK880103")
            bags = S.parse_lines(text)
        else:
            c = st.columns(3)
            prefix = c[0].text_input("Awalan", "K")
            start = c[1].number_input("Mulai dari nomor", 1, 99_999_999, 880101)
            count = c[2].number_input("Jumlah kantong", 1, 50, 5)
            bags = [f"{prefix}{int(start) + index}" for index in range(int(count))]
        donors = S.parse_lines(st.text_area("Kode donor (opsional, urutan sama dengan nomor kantong)", height=70))
        if bags:
            st.caption(f"**{len(bags)} kantong** akan dicatat: {', '.join(bags[:12])}{' …' if len(bags) > 12 else ''}")
        U.banner(f"Lokasi awal otomatis <b>{esc(S.QUARANTINE_LOCATION)}</b> dengan status <b>Karantina</b>. "
                 "Kantong karantina tidak bisa dialokasikan maupun dikeluarkan sampai lolos pemeriksaan.", "amber")
        visual = st.checkbox("Saya sudah cek visual: kondisi fisik, segel, label, dan suhu kiriman sesuai")
        notes = st.text_input("Catatan (opsional)")
        if st.button("Simpan & buat QR", type="primary", icon=":material/qr_code_2:", disabled=not allowed):
            ok, ids = U.act(lambda: S.receive_units(
                me, supplier=supplier, bag_numbers=bags, abo=abo, rhesus=rhesus, component=component,
                volume_ml=int(volume), collection_date=collection, received_date=received, expiry_date=expiry,
                temperature=float(temperature), visual_ok=visual, notes=notes, donor_codes=donors),
                lambda ids: f"{len(ids)} kantong tercatat dengan status Karantina")
            if ok:
                st.session_state["last_received"] = ids
                st.rerun()


@st.dialog("Terima kiriman UTD", width="large")
def _manifest_dialog(manifest_id: str) -> None:
    me = _me()
    manifest = S.fetch_one("SELECT * FROM manifests WHERE id = ?", (manifest_id,))
    items = S.fetch_all("SELECT * FROM manifest_items WHERE manifest_id = ? ORDER BY id", (manifest_id,))
    U.kv([("Manifest", esc(manifest["id"])), ("UTD", esc(manifest["supplier"])), ("Surat jalan", esc(manifest["document_number"])),
          ("Kurir", esc(manifest["courier"])), ("Dikirim", fmt_dt(manifest["sent_at"])),
          ("Permintaan stok", esc(manifest["supply_request_id"] or "-"))])
    st.write("")
    c = st.columns(2)
    temperature = c[0].number_input("Suhu kotak transport saat tiba (°C)", -40.0, 30.0, 4.0, step=0.5)
    location = c[1].selectbox("Lokasi awal", [S.QUARANTINE_LOCATION], disabled=True)
    documents = st.checkbox("Surat jalan & hasil uji saring IMS lengkap dan sesuai")
    st.markdown("**Inspeksi per kantong** — centang *Tolak* bila bocor, hemolisis, segel rusak, atau label tidak sesuai. "
                "Kantong yang ditolak otomatis diajukan retur ke UTD.")
    rejections: dict[int, str] = {}
    for item in items:
        cols = st.columns([4, 1, 3], vertical_alignment="center")
        cols[0].markdown(f'**{item["bag_number"]}** · {item["abo"]}{item["rhesus"]} {item["component"]} · '
                         f'{item["volume_ml"]} mL · ED {fmt_date(item["expiry_date"])}')
        if cols[1].checkbox("Tolak", key=f"rej_{item['id']}"):
            rejections[item["id"]] = cols[2].text_input("Alasan", key=f"rr_{item['id']}", label_visibility="collapsed",
                                                        placeholder="Alasan penolakan")
    if st.button("Konfirmasi penerimaan", type="primary", icon=":material/inventory:"):
        ok, result = U.act(lambda: S.receive_manifest(me, manifest_id, transport_temp=float(temperature),
                                                      documents_ok=documents, rejections=rejections, location=location),
                           lambda r: f"{len(r['accepted'])} kantong diterima (Karantina), {len(r['rejected'])} ditolak")
        if ok:
            if result["accepted"]:
                st.session_state["last_received"] = result["accepted"]
            st.rerun()


def _receive_manifests(me: dict, pending: list[dict]) -> None:
    if not pending:
        st.caption("Tidak ada kiriman UTD yang sedang dalam perjalanan.")
    for manifest in pending:
        with U.panel(f"mf_{manifest['id']}"):
            cols = st.columns([5, 1.4], vertical_alignment="center")
            cols[0].markdown(
                f'<b>{esc(manifest["id"])}</b> {chip(manifest["status"])} · {manifest["n"]} kantong dari {esc(manifest["supplier"])}'
                f'<div class="li-sub">Surat jalan {esc(manifest["document_number"])} · kurir {esc(manifest["courier"])} · '
                f'dikirim {U.fmt_time(manifest["sent_at"])}</div>', unsafe_allow_html=True)
            if S.can(me, "manifest.receive") and cols[1].button("Terima & inspeksi", key=f"rcv_{manifest['id']}",
                                                                type="primary", width="stretch"):
                _manifest_dialog(manifest["id"])
            items = S.fetch_all("SELECT bag_number, abo || rhesus AS gol, component, volume_ml, expiry_date FROM manifest_items WHERE manifest_id = ?",
                                (manifest["id"],))
            U.table(items, {"bag_number": "No. kantong", "gol": "Gol.", "component": "Komponen", "volume_ml": "mL",
                            "expiry_date": "Kedaluwarsa"}, key=f"mfi_{manifest['id']}")


# ==========================================================================
# PEMERIKSAAN
# ==========================================================================
def page_pemeriksaan() -> None:
    me = _me()
    settings = S.get_settings()
    U.page_title("Pemeriksaan kantong",
                 "Kantong Karantina wajib diperiksa. Hanya hasil Layak (semua kriteria terpenuhi) yang memindahkan kantong ke stok.",
                 "Operasional")
    units = S.fetch_all("SELECT * FROM blood_units WHERE status = ? ORDER BY received_at", (S.KARANTINA,))
    for unit in units:
        hours = (S.now() - S.parse_ts(unit["received_at"])).total_seconds() / 3600
        unit["hours"] = round(hours, 1)
        unit["gol"] = f'{unit["abo"]}{unit["rhesus"]}'
        unit["warn"] = "⚠ terlalu lama" if hours > settings["quarantine_alert_hours"] else ""
    late = sum(1 for unit in units if unit["warn"])
    U.kpi_row([
        ("Karantina", len(units), "menunggu pemeriksaan", "amber"),
        (f"> {settings['quarantine_alert_hours']} jam", late, "perlu segera diperiksa", "red"),
        ("Tidak layak (belum dimusnahkan)", S.fetch_one("SELECT COUNT(*) AS n FROM blood_units WHERE status = ?",
                                                         (S.TIDAK_LAYAK,))["n"], "ajukan pemusnahan / retur", "gray"),
    ])
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with U.panel("exam_list", "Antrean karantina", "Pilih baris untuk mencatat pemeriksaan"):
            selected = U.table(units, {"unit_id": "ID unit", "bag_number": "No. kantong", "gol": "Gol.", "component": "Komp.",
                                       "expiry_date": "Kedaluwarsa", "hours": "Jam di karantina", "warn": "Catatan",
                                       "supplier": "Sumber"},
                               key="exam_tbl", select=True, empty="Tidak ada kantong karantina. 🎉")
    with right:
        with U.panel("exam_form", "Catat pemeriksaan"):
            if not selected:
                st.caption("Pilih kantong dari antrean.")
                return
            U.unit_card(selected)
            if not S.can(me, "unit.examine"):
                st.info("Hanya Petugas BDRS yang dapat mencatat pemeriksaan.")
                return
            with st.form(f"exam_{selected['unit_id']}"):
                abo_ok = st.checkbox(f"Golongan ABO hasil uji sesuai label ({selected['abo']})")
                rh_ok = st.checkbox(f"Rhesus hasil uji sesuai label ({selected['rhesus']})")
                st.markdown("**Kriteria fisik & dokumen**")
                checks = U.checklist(S.EXAM_CHECKLIST, f"ex_{selected['unit_id']}")
                result = st.radio("Hasil", ["Layak", "Tidak layak"], horizontal=True)
                locations = [loc for loc in S.LOCATIONS if loc != S.QUARANTINE_LOCATION]
                location = st.selectbox("Pindahkan ke lokasi stok (bila layak)", locations,
                                        index=locations.index(S.DEFAULT_LOCATION[selected["component"]]))
                notes = st.text_area("Catatan / alasan (wajib bila tidak layak)", height=70)
                if st.form_submit_button("Simpan hasil pemeriksaan", type="primary"):
                    ok, _ = U.act(lambda: S.examine_unit(me, selected["unit_id"], abo_match=abo_ok, rh_match=rh_ok,
                                                         checklist=checks, result=result, notes=notes, location=location),
                                  f"{selected['unit_id']}: {'masuk stok (Tersedia)' if result == 'Layak' else 'Tidak layak'}")
                    if ok:
                        st.rerun()


# ==========================================================================
# INVENTORI
# ==========================================================================
def page_inventori() -> None:
    me = _me()
    settings = S.get_settings()
    U.page_title("Inventori kantong darah", "Seluruh kantong beserta status, lokasi, dan sisa umur simpan", "Operasional")
    c = st.columns([1, 1, 1.4, 2])
    group = c[0].selectbox("Golongan", ["Semua", *S.BLOOD_GROUPS])
    component = c[1].selectbox("Komponen", ["Semua", *S.COMPONENTS])
    status_options = ["Di penyimpanan", "Semua", *S.UNIT_STATUSES]
    status = c[2].selectbox("Status", status_options)
    query = c[3].text_input("Cari ID unit / no. kantong / kode donor")
    clauses, params = [], []
    if group != "Semua":
        clauses.append("abo || rhesus = ?")
        params.append(group)
    if component != "Semua":
        clauses.append("component = ?")
        params.append(component)
    if status == "Di penyimpanan":
        clauses.append(f"status IN ({','.join('?' * len(S.IN_STORAGE_STATUSES))})")
        params.extend(S.IN_STORAGE_STATUSES)
    elif status != "Semua":
        clauses.append("status = ?")
        params.append(status)
    if query.strip():
        clauses.append("(unit_id LIKE ? OR bag_number LIKE ? OR UPPER(COALESCE(donor_code,'')) LIKE ?)")
        params.extend([f"%{query.strip().upper()}%"] * 3)
    rows = S.fetch_all("SELECT * FROM blood_units" + (" WHERE " + " AND ".join(clauses) if clauses else "")
                       + " ORDER BY expiry_date, received_at", params)
    for row in rows:
        row["gol"] = f'{row["abo"]}{row["rhesus"]}'
        row["left"] = S.days_left(row["expiry_date"])
        row["used"] = S.shelf_life_used_pct(row)
        flags = []
        if row["recall_flag"]:
            flags.append("Recall")
        if row["status"] not in S.FINAL_STATUSES and row["left"] < 0:
            flags.append("Kedaluwarsa – diblokir")
        elif row["status"] in S.IN_STORAGE_STATUSES and row["left"] <= settings["near_expiry_days"]:
            flags.append("Mendekati ED")
        if row["status"] == S.KARANTINA:
            flags.append("Belum diperiksa")
        row["flags"] = ", ".join(flags)
    st.caption(f"{len(rows)} kantong")
    left, right = st.columns([3, 2])
    with left:
        selected = U.table(rows, {"unit_id": "ID unit", "bag_number": "No. kantong", "gol": "Gol.", "component": "Komp.",
                                  "status": "Status", "expiry_date": "Kedaluwarsa", "left": "Sisa hari", "used": "Umur simpan",
                                  "location": "Lokasi", "flags": "Peringatan"},
                           key="inv_tbl", select=True, height=560, empty="Tidak ada kantong sesuai filter.",
                           column_config={"Umur simpan": st.column_config.ProgressColumn("Umur simpan", format="%d%%",
                                                                                         min_value=0, max_value=100)})
    with right:
        with U.panel("inv_detail", "Detail kantong"):
            if not selected:
                st.caption("Pilih kantong untuk melihat detail, QR, dan riwayat.")
                return
            _unit_panel(me, selected)


def _unit_panel(me: dict, unit: dict) -> None:
    U.unit_card(unit)
    reason = U.issue_block_reason(unit)
    if unit["status"] not in S.FINAL_STATUSES and unit["status"] != S.DIKELUARKAN:
        if reason:
            U.banner(f"<b>Tidak bisa dikeluarkan:</b> {esc(reason)}", "red" if unit["recall_flag"] or S.is_expired(unit)
                     or unit["status"] == S.KARANTINA else "amber")
        else:
            U.banner("<b>Siap dikeluarkan</b> setelah scan QR dan checklist verifikasi di menu Distribusi.", "green")
    stages = S.unit_stages(unit)
    current = next((index for index, (_, done) in enumerate(stages) if not done), len(stages))
    U.stepper([(label, "done" if done else ("cur" if index == current else "todo"))
               for index, (label, done) in enumerate(stages)])
    cols = st.columns([1, 2])
    with cols[0]:
        md(U.qr_label_html(unit))
    with cols[1]:
        U.unit_details(unit)
    if S.can(me, "unit.move") and unit["status"] in (S.KARANTINA, S.TERSEDIA, S.SIAP):
        with st.expander("Pindah lokasi penyimpanan"):
            options = [loc for loc in S.LOCATIONS if loc != unit["location"]]
            new_location = st.selectbox("Lokasi baru", options, key=f"mv_{unit['unit_id']}")
            if st.button("Pindahkan", key=f"mvb_{unit['unit_id']}"):
                if U.act(lambda: S.move_unit(me, unit["unit_id"], new_location), "Lokasi diperbarui")[0]:
                    st.rerun()
    st.markdown("**Riwayat terbaru**")
    U.timeline(S.unit_events(unit["unit_id"])[-5:])
    if U.has_page("tracking") and st.button("Lihat jejak lengkap", icon=":material/timeline:", key=f"tr_{unit['unit_id']}"):
        st.session_state["track_query"] = unit["unit_id"]
        U.go("tracking")


# ==========================================================================
# PERMINTAAN DARAH
# ==========================================================================
def page_permintaan() -> None:
    me = _me()
    scope = U.ward_unit(me)
    U.page_title("Permintaan darah",
                 f"Permintaan dari {scope}" if scope else "Verifikasi, pantau, dan tindak lanjuti permintaan dari unit layanan",
                 "Operasional" if not scope else "Ruangan")
    top = st.columns([4, 1.3])
    with top[0]:
        status = st.pills("Status", ["Aktif", "Semua", *S.REQUEST_STATUSES], default="Aktif", label_visibility="collapsed")
    if S.can(me, "request.create"):
        if top[1].button("Buat permintaan", icon=":material/add:", type="primary", width="stretch") \
                or st.session_state.pop("open_create_request", False):
            _create_request_dialog()
    rows = _requests(me)
    if status == "Aktif":
        rows = [row for row in rows if row["status"] not in S.REQ_CLOSED]
    elif status and status != "Semua":
        rows = [row for row in rows if row["status"] == status]
    for row in rows:
        row["gol"] = f'{row["abo"]}{row["rhesus"]}'
        row["pasien"] = f'{row["patient_name"]} ({row["mrn"]})'
    selected = U.table(rows, {"id": "ID", "priority": "Prioritas", "pasien": "Pasien", "service_unit": "Unit",
                              "gol": "Gol.", "component": "Komp.", "quantity": "Jml", "status": "Status",
                              "sample_status": "Sampel", "created_at": "Diajukan"},
                       key="req_tbl", select=True, height=300, empty="Tidak ada permintaan.",
                       formatters={"created_at": U.fmt_time})
    focus = st.session_state.get("focus_request")
    if selected is None and focus:
        selected = next((row for row in _requests(me) if row["id"] == focus), None)
    if selected is None:
        st.caption("Pilih permintaan untuk melihat detail dan tindakan.")
        return
    st.session_state["focus_request"] = selected["id"]
    _request_detail(me, selected["id"])


def _request_steps(request: dict, progress: dict) -> list[tuple[str, str]]:
    status, sample = request["status"], request["sample_status"]
    qty = request["quantity"]
    verified = status not in (S.REQ_MENUNGGU, S.REQ_DITOLAK)
    sample_done = sample == S.SAMPLE_DITERIMA
    reserved = progress["allocated"] + progress["issued"] >= qty
    issued = progress["issued"] >= qty
    steps = [("Diajukan", "done")]
    steps.append(("Diverifikasi", "bad" if status == S.REQ_DITOLAK else ("done" if verified else "cur")))
    if sample in (S.SAMPLE_ULANG, S.SAMPLE_DISCREPANCY):
        steps.append(("Sampel", "bad"))
    else:
        steps.append(("Sampel diterima", "done" if sample_done else ("cur" if verified else "todo")))
    steps.append(("Crossmatch", "done" if reserved or issued else ("cur" if sample_done and verified else "todo")))
    steps.append(("Siap diambil", "done" if status in (S.REQ_SIAP, S.REQ_SELESAI) or issued else "todo"))
    steps.append(("Dikeluarkan", "done" if issued else ("cur" if status == S.REQ_SIAP else "todo")))
    steps.append(("Dibatalkan", "bad") if status == S.REQ_DIBATALKAN else ("Selesai", "done" if status == S.REQ_SELESAI else "todo"))
    return steps


def _request_detail(me: dict, request_id: str) -> None:
    request = _request(request_id)
    progress = S.request_progress(request_id)
    outstanding = S.fetch_all("SELECT unit_id FROM blood_units WHERE allocated_request_id = ? AND status = ?",
                              (request_id, S.DIKELUARKAN))
    with U.panel("req_detail"):
        head = st.columns([4, 3], vertical_alignment="center")
        head[0].markdown(
            f'<p class="page-title" style="font-size:1.2rem">{esc(request["id"])} · {esc(request["patient_name"])}</p>'
            f'{chip(request["status"])} {chip(request["priority"])} {chip("Sampel: " + request["sample_status"], U.STATUS_TONE.get(request["sample_status"]))}',
            unsafe_allow_html=True)
        head[1].markdown(
            f'<div style="text-align:right"><span style="font-size:1.6rem;font-weight:800;color:#B3122E">'
            f'{esc(request["abo"])}{esc(request["rhesus"])}</span> &nbsp;<b>{esc(request["component"])} × {request["quantity"]}</b>'
            f'<div class="li-sub">dialokasikan {progress["allocated"]} · dalam uji {progress["in_test"]} · '
            f'dikeluarkan {progress["issued"]}</div></div>', unsafe_allow_html=True)
        U.stepper(_request_steps(request, progress))
        if request["investigation"]:
            U.banner(f"<b>Perlu pemeriksaan lanjutan:</b> {esc(request['investigation'])}", "red")
        if request["reject_reason"]:
            U.banner(f"<b>Ditolak:</b> {esc(request['reject_reason'])}", "red")
        if request["cancel_reason"]:
            U.banner(f"<b>Dibatalkan:</b> {esc(request['cancel_reason'])}", "amber")
        if outstanding and request["status"] == S.REQ_DIBATALKAN:
            U.banner("Kantong masih di ruangan dan wajib dikembalikan ke BDRS: "
                     + ", ".join(esc(row["unit_id"]) for row in outstanding), "red")
        cols = st.columns(2)
        with cols[0]:
            U.kv([("Pasien", f'{esc(request["patient_name"])} · RM {esc(request["mrn"])}'),
                  ("Tanggal lahir", fmt_date(request["birth_date"]) if request["birth_date"] else "-"),
                  ("Riwayat golongan", esc(f'{request["abo_history"]}{request["rh_history"]}' if request["abo_history"] else "belum ada")),
                  ("Unit layanan", esc(request["service_unit"])), ("Dokter peminta", esc(request["requesting_doctor"])),
                  ("Diagnosis", esc(request["diagnosis"]))])
        with cols[1]:
            U.kv([("Indikasi", esc(request["indication"])), ("Nilai lab", esc(request["lab_value"] or "-")),
                  ("Dibutuhkan", fmt_date(request["needed_date"])), ("Informed consent", "Tersedia" if request["consent"] else "-"),
                  ("Diajukan", f'{fmt_dt(request["created_at"])} · {esc(request["created_by"])}'),
                  ("Diputuskan", f'{fmt_dt(request["decided_at"])} · {esc(request["decided_by"])}' if request["decided_by"] else "-")])
        st.write("")
        _request_actions(me, request, progress, bool(outstanding))
        tabs = st.tabs(["Sampel", "Crossmatch", "Distribusi"])
        with tabs[0]:
            U.table(S.fetch_all("SELECT * FROM samples WHERE request_id = ? ORDER BY collected_at", (request_id,)),
                    {"id": "ID", "collected_at": "Diambil", "collected_by": "Oleh", "status": "Status",
                     "tested_abo": "ABO uji", "tested_rh": "Rh uji", "reason": "Keterangan", "received_by": "Diterima oleh"},
                    key="rq_smp", formatters={"collected_at": U.fmt_time})
        with tabs[1]:
            U.table(S.fetch_all("SELECT * FROM crossmatches WHERE request_id = ? ORDER BY started_at", (request_id,)),
                    {"id": "ID", "unit_id": "Unit", "method": "Metode", "result": "Hasil", "tested_by": "Petugas",
                     "tested_at": "Waktu hasil", "dpjp": "DPJP (darurat)"}, key="rq_xm", formatters={"tested_at": U.fmt_time})
        with tabs[2]:
            U.table(S.fetch_all("SELECT * FROM distributions WHERE request_id = ? ORDER BY issued_at", (request_id,)),
                    {"id": "ID", "unit_id": "Unit", "issued_at": "Keluar", "received_by_name": "Diterima", "issued_by": "Petugas",
                     "outcome": "Status", "return_reason": "Alasan kembali"}, key="rq_ds", formatters={"issued_at": U.fmt_time})


def _request_actions(me: dict, request: dict, progress: dict, has_outstanding: bool) -> None:
    status, sample = request["status"], request["sample_status"]
    closed = status in S.REQ_CLOSED
    buttons = []
    if S.can(me, "request.decide") and status == S.REQ_MENUNGGU:
        buttons.append(("Verifikasi & putuskan", ":material/gavel:", "primary", lambda: _decide_dialog(request["id"])))
    if S.can(me, "sample.collect") and not closed and sample in (S.SAMPLE_BELUM, S.SAMPLE_ULANG, S.SAMPLE_DISCREPANCY):
        buttons.append(("Ambil & kirim sampel", ":material/science:", "primary", lambda: _sample_dialog(request["id"])))
    if S.can(me, "crossmatch.record") and status in (S.REQ_DISETUJUI, S.REQ_SIAP) and sample == S.SAMPLE_DITERIMA \
            and progress["remaining"] > 0:
        buttons.append(("Proses crossmatch", ":material/biotech:", "primary", lambda: _goto_crossmatch(request["id"])))
    if S.can(me, "emergency.release") and request["priority"] == "CITO" and not closed and progress["remaining"] > 0:
        buttons.append(("Pelepasan darurat", ":material/emergency:", "secondary", lambda: _emergency_dialog(request["id"])))
    if S.can(me, "unit.issue") and status == S.REQ_SIAP:
        buttons.append(("Keluarkan darah", ":material/outbox:", "primary", lambda: U.go("distribusi")))
    if S.can(me, "request.transfer") and not closed:
        buttons.append(("Pindah ruangan", ":material/move_down:", "secondary", lambda: _transfer_dialog(request["id"])))
    if S.can(me, "request.cancel") and (not closed or (status == S.REQ_SELESAI and has_outstanding)):
        buttons.append(("Batalkan", ":material/cancel:", "secondary", lambda: _cancel_dialog(request["id"])))
    if not buttons:
        return
    cols = st.columns(len(buttons) + max(0, 5 - len(buttons)))
    for column, (label, icon, kind, handler) in zip(cols, buttons):
        if column.button(label, icon=icon, type=kind, key=f"ra_{label}_{request['id']}", width="stretch"):
            handler()


def _goto_crossmatch(request_id: str) -> None:
    st.session_state["focus_xm"] = request_id
    U.go("crossmatch")


def _available(group_abo: str, rhesus: str, component: str) -> int:
    return S.fetch_one(
        """SELECT COUNT(*) AS n FROM blood_units WHERE status = ? AND abo = ? AND rhesus = ? AND component = ?
           AND expiry_date >= ? AND recall_flag = 0""", (S.TERSEDIA, group_abo, rhesus, component, str(S.today())))["n"]


@st.dialog("Buat permintaan darah", width="large")
def _create_request_dialog() -> None:
    me = _me()
    st.caption("Formulir permintaan lengkap + indikasi klinis + informed consent wajib sebelum order diproses BDRS.")
    c = st.columns(3)
    patient = c[0].text_input("Nama pasien *")
    mrn = c[1].text_input("No. rekam medis *")
    birth = c[2].date_input("Tanggal lahir", value=None, max_value=S.today(), min_value=S.today() - timedelta(days=365 * 110),
                            format="DD/MM/YYYY")
    c = st.columns(3)
    if me["role"] in S.WARD_ROLES:
        unit = c[0].selectbox("Unit layanan", [me["service_unit"]], disabled=True)
    else:
        unit = c[0].selectbox("Unit layanan", S.SERVICE_UNITS)
    if me["role"] == S.ROLE_DOKTER:
        doctor = c[1].selectbox("Dokter peminta", [me["full_name"]], disabled=True)
    else:
        doctors = [row["full_name"] for row in S.fetch_all(
            "SELECT full_name FROM users WHERE role = ? AND service_unit = ? AND is_active = 1", (S.ROLE_DOKTER, unit))]
        doctor = c[1].selectbox("Dokter peminta *", doctors) if doctors else c[1].text_input("Dokter peminta *")
    diagnosis = c[2].text_input("Diagnosis *")
    c = st.columns(4)
    abo = c[0].selectbox("Golongan ABO", S.ABO_GROUPS)
    rhesus = c[1].selectbox("Rhesus", S.RHESUS)
    component = c[2].selectbox("Komponen", list(S.COMPONENTS), index=1)
    quantity = c[3].number_input("Jumlah kantong", 1, 10, 1)
    stock = _available(abo, rhesus, component)
    tone = "green" if stock >= quantity else ("amber" if stock else "red")
    U.banner(f"Stok {esc(abo)}{esc(rhesus)} {esc(component)} tersedia saat ini: <b>{stock} kantong</b>"
             + ("" if stock >= quantity else " — BDRS akan berkoordinasi dengan UTD."), tone)
    c = st.columns(3)
    priority = c[0].radio("Prioritas", S.PRIORITIES, horizontal=True)
    needed = c[1].date_input("Dibutuhkan tanggal", S.today(), min_value=S.today(), format="DD/MM/YYYY")
    lab = c[2].text_input("Nilai lab pendukung", placeholder="mis. Hb 7,2 g/dL")
    indication = st.text_area("Indikasi klinis *", height=70)
    consent = st.checkbox("Informed consent transfusi sudah ditandatangani pasien / keluarga")
    if st.button("Kirim ke BDRS", type="primary", icon=":material/send:"):
        ok, request_id = U.act(lambda: S.create_request(
            me, patient_name=patient, mrn=mrn, birth_date=birth, service_unit=unit, doctor=doctor or "",
            diagnosis=diagnosis, abo=abo, rhesus=rhesus, component=component, quantity=int(quantity), priority=priority,
            needed_date=needed, indication=indication, lab_value=lab, consent=consent),
            lambda rid: f"Permintaan {rid} terkirim ke BDRS")
        if ok:
            st.session_state["focus_request"] = request_id
            st.rerun()


@st.dialog("Verifikasi permintaan", width="medium")
def _decide_dialog(request_id: str) -> None:
    me = _me()
    request = _request(request_id)
    stock = _available(request["abo"], request["rhesus"], request["component"])
    st.markdown(f"**{request['id']}** · {request['patient_name']} · {request['abo']}{request['rhesus']} "
                f"{request['component']} × {request['quantity']} · {request['priority']}")
    st.caption(f"Indikasi: {request['indication']} · lab: {request['lab_value'] or '-'}")
    U.banner(f"Stok tersedia: <b>{stock}</b> kantong", "green" if stock >= request["quantity"] else "amber")
    decision = st.radio("Keputusan", ["Setujui", "Tolak"], horizontal=True)
    if decision == "Setujui":
        complete = st.checkbox("Formulir lengkap, indikasi jelas, dan informed consent tersedia")
        if st.button("Setujui permintaan", type="primary"):
            if U.act(lambda: S.decide_request(me, request_id, approve=True, form_complete=complete),
                     f"{request_id} disetujui — menunggu sampel / crossmatch")[0]:
                st.rerun()
    else:
        reason = st.text_area("Alasan penolakan / data yang perlu dilengkapi")
        if st.button("Tolak permintaan", type="primary"):
            if U.act(lambda: S.decide_request(me, request_id, approve=False, reason=reason), f"{request_id} ditolak")[0]:
                st.rerun()


@st.dialog("Ambil & kirim sampel pasien", width="medium")
def _sample_dialog(request_id: str) -> None:
    me = _me()
    request = _request(request_id)
    U.kv([("Pasien", esc(request["patient_name"])), ("No. RM", esc(request["mrn"])),
          ("Tanggal lahir", fmt_date(request["birth_date"]) if request["birth_date"] else "-"),
          ("Permintaan", f'{esc(request["id"])} · {esc(request["abo"])}{esc(request["rhesus"])} {esc(request["component"])}')])
    if request["sample_status"] in (S.SAMPLE_ULANG, S.SAMPLE_DISCREPANCY):
        U.banner("Sampel sebelumnya ditolak / discrepancy — verifikasi ulang identitas sebelum mengambil sampel baru.", "red")
    identity = st.checkbox("Identitas pasien diverifikasi di sisi pasien (nama, No. RM, tanggal lahir — gelang identitas)")
    label = st.checkbox("Tabung dilabeli di sisi pasien dan label cocok dengan formulir permintaan")
    if st.button("Kirim sampel ke BDRS", type="primary", icon=":material/send:"):
        ok, sample_id = U.act(lambda: S.collect_sample(me, request_id, identity_verified=identity, label_ok=label),
                              lambda sid: f"Sampel {sid} dikirim ke BDRS")
        if ok:
            st.rerun()


@st.dialog("Batalkan permintaan", width="medium")
def _cancel_dialog(request_id: str) -> None:
    me = _me()
    outstanding = S.fetch_all("SELECT unit_id FROM blood_units WHERE allocated_request_id = ? AND status = ?",
                              (request_id, S.DIKELUARKAN))
    reason = st.selectbox("Alasan", S.CANCEL_REASONS)
    notes = st.text_input("Keterangan")
    st.caption("Reservasi kantong (Siap keluar / crossmatch) otomatis dilepas kembali ke stok.")
    if outstanding:
        U.banner("Kantong sudah di ruangan dan wajib dikembalikan: " + ", ".join(esc(r["unit_id"]) for r in outstanding), "amber")
    if st.button("Batalkan permintaan", type="primary"):
        if U.act(lambda: S.cancel_request(me, request_id, reason=reason, notes=notes), f"{request_id} dibatalkan")[0]:
            st.rerun()


@st.dialog("Pasien pindah ruangan", width="small")
def _transfer_dialog(request_id: str) -> None:
    me = _me()
    request = _request(request_id)
    options = [unit for unit in S.SERVICE_UNITS if unit != request["service_unit"]]
    new_unit = st.selectbox("Unit tujuan", options)
    notes = st.text_input("Keterangan")
    if me["role"] in S.WARD_ROLES:
        st.caption("Setelah dipindah, permintaan ini dikelola oleh unit tujuan.")
    if st.button("Simpan", type="primary"):
        if U.act(lambda: S.transfer_request(me, request_id, new_unit=new_unit, notes=notes), "Lokasi pasien diperbarui")[0]:
            st.session_state.pop("focus_request", None)
            st.rerun()


# ==========================================================================
# SAMPEL
# ==========================================================================
def page_sampel() -> None:
    me = _me()
    U.page_title("Sampel pasien", "Pengambilan sampel di ruangan dan penerimaan di BDRS (kelayakan, masa berlaku, discrepancy)",
                 "Operasional")
    scope = U.ward_unit(me)
    if S.can(me, "sample.collect"):
        needed = [row for row in _requests(me) if row["status"] not in S.REQ_CLOSED and row["sample_status"]
                  in (S.SAMPLE_BELUM, S.SAMPLE_ULANG, S.SAMPLE_DISCREPANCY)]
        with U.panel("smp_need", f"Perlu diambil ({len(needed)})", "Ambil dan labeli sampel di sisi pasien"):
            if not needed:
                st.caption("Tidak ada sampel yang perlu diambil.")
            for row in needed:
                cols = st.columns([5, 1.3], vertical_alignment="center")
                cols[0].markdown(_li(f'{esc(row["id"])} · {esc(row["patient_name"])} ({esc(row["mrn"])})',
                                     f'{esc(row["abo"])}{esc(row["rhesus"])} {esc(row["component"])} × {row["quantity"]}',
                                     chip(row["sample_status"]) + (" " + chip("CITO") if row["priority"] == "CITO" else "")),
                                 unsafe_allow_html=True)
                if cols[1].button("Ambil sampel", key=f"smp_{row['id']}", type="primary", width="stretch"):
                    _sample_dialog(row["id"])
    sql = """SELECT s.*, r.service_unit, r.abo, r.rhesus, r.component, r.priority, p.name AS patient_name, p.mrn,
                    p.abo_history, p.rh_history FROM samples s JOIN blood_requests r ON r.id = s.request_id
             JOIN patients p ON p.id = r.patient_id"""
    params: tuple = ()
    if scope:
        sql += " WHERE r.service_unit = ?"
        params = (scope,)
    samples = S.fetch_all(sql + " ORDER BY s.collected_at DESC", params)
    if S.can(me, "sample.decide"):
        incoming = [row for row in samples if row["status"] == S.SAMPLE_DIKIRIM]
        left, right = st.columns([3, 2])
        with left:
            with U.panel("smp_in", f"Sampel masuk ({len(incoming)})", "Pilih sampel untuk diterima atau ditolak"):
                for row in incoming:
                    row["pasien"] = f'{row["patient_name"]} ({row["mrn"]})'
                    row["minta"] = f'{row["abo"]}{row["rhesus"]} {row["component"]}'
                selected = U.table(incoming, {"id": "ID", "request_id": "Permintaan", "priority": "Prioritas", "pasien": "Pasien",
                                              "minta": "Diminta", "service_unit": "Unit", "collected_at": "Diambil"},
                                   key="smp_tbl", select=True, empty="Tidak ada sampel masuk.",
                                   formatters={"collected_at": U.fmt_time})
        with right:
            with U.panel("smp_form", "Penerimaan sampel"):
                if selected:
                    _receive_sample_form(me, selected)
                else:
                    st.caption("Pilih sampel dari daftar.")
    with U.panel("smp_hist", "Riwayat sampel"):
        U.table(samples, {"id": "ID", "request_id": "Permintaan", "patient_name": "Pasien", "service_unit": "Unit",
                          "collected_at": "Diambil", "collected_by": "Oleh", "status": "Status", "reason": "Keterangan"},
                key="smp_hist_tbl", formatters={"collected_at": U.fmt_time})


def _receive_sample_form(me: dict, sample: dict) -> None:
    validity = S.get_settings()["sample_validity_hours"]
    age = (S.now() - S.parse_ts(sample["collected_at"])).total_seconds() / 3600
    md(f'<b>{esc(sample["id"])}</b> · {esc(sample["patient_name"])} · diminta <b>{esc(sample["abo"])}{esc(sample["rhesus"])}</b>'
       f'<div class="li-sub">Riwayat golongan pasien: {esc((sample["abo_history"] or "") + (sample["rh_history"] or "")) or "belum ada"}'
       f' · umur sampel {age:.1f} jam (maks {validity} jam)</div>')
    if age > validity:
        U.banner("Sampel melewati masa berlaku — akan ditolak otomatis.", "red")
    with st.form(f"smpf_{sample['id']}"):
        criteria = U.checklist(S.SAMPLE_CRITERIA, f"sc_{sample['id']}")
        c = st.columns(2)
        abo = c[0].selectbox("Hasil uji ABO", S.ABO_GROUPS, index=S.ABO_GROUPS.index(sample["abo"]))
        rh = c[1].selectbox("Hasil uji Rhesus", S.RHESUS, index=S.RHESUS.index(sample["rhesus"]))
        notes = st.text_input("Catatan")
        st.caption("Sistem otomatis menolak sampel yang tidak memenuhi kriteria dan menahan bila golongan tidak cocok (discrepancy).")
        if st.form_submit_button("Simpan hasil penerimaan", type="primary"):
            ok, result = U.act(lambda: S.receive_sample(me, sample["id"], criteria=criteria, tested_abo=abo,
                                                        tested_rh=rh, notes=notes),
                               lambda r: {"Diterima": "Sampel diterima — lanjut crossmatch",
                                          "Ditolak": "Sampel ditolak — ruangan diminta mengambil ulang",
                                          "Discrepancy": "Discrepancy golongan — sampel ditahan, ambil ulang"}[r])
            if ok:
                st.rerun()


# ==========================================================================
# CROSSMATCH
# ==========================================================================
def page_crossmatch() -> None:
    me = _me()
    U.page_title("Crossmatch & alokasi",
                 "Sistem menyarankan kantong kedaluwarsa terdekat (FEFO). Kompatibel → Siap keluar; inkompatibel → kembali ke stok.",
                 "Operasional")
    active = _requests(me, "r.status IN (?, ?, ?)", (S.REQ_MENUNGGU, S.REQ_DISETUJUI, S.REQ_SIAP))
    queue = []
    for row in active:
        progress = S.request_progress(row["id"])
        row.update(progress)
        row["gol"] = f'{row["abo"]}{row["rhesus"]} {row["component"]}'
        row["stok"] = _available(row["abo"], row["rhesus"], row["component"])
        if row["status"] != S.REQ_MENUNGGU and row["sample_status"] == S.SAMPLE_DITERIMA and progress["remaining"] > 0:
            queue.append(row)
    pending = S.fetch_all(
        """SELECT x.*, p.name AS patient_name FROM crossmatches x JOIN blood_requests r ON r.id = x.request_id
           JOIN patients p ON p.id = r.patient_id WHERE x.result = 'Dalam proses' ORDER BY x.started_at""")
    cito = [row for row in active if row["priority"] == "CITO" and row["remaining"] > 0]
    U.kpi_row([("Antrean crossmatch", len(queue), "sampel diterima, kebutuhan belum terpenuhi", "blue"),
               ("Hasil menunggu", len(pending), "crossmatch dalam proses", "violet"),
               ("CITO aktif", len(cito), "bisa pelepasan darurat", "red")])
    st.write("")
    focus = st.session_state.pop("focus_xm", None)
    left, right = st.columns([2, 3])
    with left:
        with U.panel("xm_queue", "Antrean", "Pilih permintaan"):
            selected = U.table(queue, {"id": "ID", "priority": "Prior.", "patient_name": "Pasien", "gol": "Kebutuhan",
                                       "remaining": "Sisa", "stok": "Stok"}, key="xm_tbl", select=True,
                               empty="Tidak ada antrean crossmatch.")
            if selected is None and focus:
                selected = next((row for row in queue if row["id"] == focus), None)
    with right:
        with U.panel("xm_form", "Pilih kantong & catat hasil"):
            if selected is None:
                st.caption("Pilih permintaan dari antrean.")
            else:
                _crossmatch_form(me, selected)
    with U.panel("xm_pending", "Hasil crossmatch menunggu", "Termasuk crossmatch paralel setelah pelepasan darurat"):
        if not pending:
            st.caption("Tidak ada crossmatch dalam proses.")
        for row in pending:
            cols = st.columns([5, 1.2, 1.2], vertical_alignment="center")
            label = "Crossmatch paralel (darurat)" if row["emergency"] else row["method"]
            cols[0].markdown(_li(f'{esc(row["id"])} · {esc(row["unit_id"])} → {esc(row["request_id"])} ({esc(row["patient_name"])})',
                                 f'{esc(label)} · mulai {U.fmt_time(row["started_at"])}' +
                                 (f' · DPJP {esc(row["dpjp"])}' if row["dpjp"] else ""), chip("Dalam proses")),
                             unsafe_allow_html=True)
            if S.can(me, "crossmatch.record"):
                for column, result in zip(cols[1:], ("Kompatibel", "Inkompatibel")):
                    if column.button(result, key=f"fx_{row['id']}_{result}", width="stretch",
                                     type="primary" if result == "Kompatibel" else "secondary"):
                        if U.act(lambda r=result: S.finish_crossmatch(me, row["id"], result=r), f"{row['id']}: {result}")[0]:
                            st.rerun()
    if cito and S.can(me, "emergency.release"):
        with U.panel("xm_cito", "Pelepasan darurat (CITO)",
                     "Kondisi mengancam jiwa: kantong dilepas atas otorisasi DPJP, crossmatch paralel menyusul"):
            for row in cito:
                cols = st.columns([5, 1.5], vertical_alignment="center")
                cols[0].markdown(_li(f'{esc(row["id"])} · {esc(row["patient_name"])} · {esc(row["service_unit"])}',
                                     f'{esc(row["gol"])} × {row["quantity"]} · sampel {esc(row["sample_status"])}',
                                     chip(row["status"])), unsafe_allow_html=True)
                if cols[1].button("Pelepasan darurat", key=f"em_{row['id']}", icon=":material/emergency:", width="stretch"):
                    _emergency_dialog(row["id"])
    with st.expander("Riwayat crossmatch"):
        U.table(S.fetch_all("SELECT * FROM crossmatches ORDER BY started_at DESC LIMIT 200"),
                {"id": "ID", "request_id": "Permintaan", "unit_id": "Unit", "method": "Metode", "result": "Hasil",
                 "tested_by": "Petugas", "started_at": "Mulai", "tested_at": "Hasil"},
                key="xm_hist", formatters={"started_at": U.fmt_time, "tested_at": U.fmt_time})


def _crossmatch_form(me: dict, request: dict) -> None:
    md(f'<b>{esc(request["id"])}</b> · {esc(request["patient_name"])} ({esc(request["mrn"])}) · {chip(request["priority"])}'
       f'<div class="li-sub">Butuh {esc(request["gol"])} × {request["quantity"]} — sisa {request["remaining"]} kantong '
       f'(dialokasikan {request["allocated"]}, dalam uji {request["in_test"]}, dikeluarkan {request["issued"]})</div>')
    if request["investigation"]:
        U.banner(esc(request["investigation"]), "amber")
    candidates = S.candidate_units(request["id"])
    if not candidates:
        U.banner("<b>Tidak ada kantong cocok yang tersedia.</b> Ajukan permintaan stok ke UTD.", "red")
        if U.has_page("pasokan") and st.button("Minta stok ke UTD", icon=":material/local_shipping:"):
            U.go("pasokan")
        return
    for rank, unit in enumerate(candidates, start=1):
        unit["rank"] = "FEFO ★" if rank == 1 else str(rank)
        unit["left"] = S.days_left(unit["expiry_date"])
    st.caption("Kandidat diurutkan kedaluwarsa terdekat (FEFO). Baris pertama adalah saran sistem.")
    picked = U.table(candidates, {"rank": "#", "unit_id": "ID unit", "bag_number": "No. kantong", "expiry_date": "Kedaluwarsa",
                                  "left": "Sisa hari", "location": "Lokasi"}, key=f"cand_{request['id']}", select=True, height=220)
    unit = picked or candidates[0]
    if not S.can(me, "crossmatch.record"):
        st.info("Hanya Petugas BDRS yang mencatat crossmatch.")
        return
    with st.form(f"xmf_{request['id']}_{unit['unit_id']}"):
        st.markdown(f"Kantong dipilih: **{unit['unit_id']}** ({unit['bag_number']})")
        c = st.columns(2)
        method = c[0].text_input("Metode", "Gel test (sesuai SOP BDRS)")
        result = c[1].radio("Hasil", ["Kompatibel", "Inkompatibel", "Dalam proses"], horizontal=True)
        notes = st.text_input("Catatan")
        if st.form_submit_button("Catat crossmatch", type="primary"):
            ok, _ = U.act(lambda: S.record_crossmatch(me, request["id"], unit["unit_id"], method=method, result=result,
                                                      notes=notes),
                          {"Kompatibel": f"{unit['unit_id']} kompatibel → Siap keluar",
                           "Inkompatibel": f"{unit['unit_id']} inkompatibel → kembali ke stok",
                           "Dalam proses": f"{unit['unit_id']} sedang diuji"}[result])
            if ok:
                st.session_state["focus_xm"] = request["id"]
                st.rerun()


@st.dialog("Pelepasan darurat (CITO)", width="large")
def _emergency_dialog(request_id: str) -> None:
    me = _me()
    request = _request(request_id)
    U.banner("Hanya untuk kondisi mengancam jiwa. Kantong dilepas sebelum crossmatch selesai atas tanggung jawab DPJP; "
             "crossmatch paralel tetap wajib dicatat setelahnya.", "red")
    st.markdown(f"**{request['id']}** · {request['patient_name']} · {request['abo']}{request['rhesus']} {request['component']}")
    candidates = S.candidate_units(request_id)
    if not candidates:
        st.error("Tidak ada kantong cocok yang tersedia.")
        return
    unit_id = st.selectbox("Kantong (FEFO)", [row["unit_id"] for row in candidates],
                           format_func=lambda uid: _unit_label(next(r for r in candidates if r["unit_id"] == uid)))
    dpjp = st.text_input("Nama DPJP yang mengotorisasi *", value=request["requesting_doctor"])
    reason = st.text_area("Alasan klinis *", placeholder="mis. perdarahan masif, syok hemoragik")
    confirmed = st.checkbox("Formulir persetujuan & tanggung jawab DPJP sudah ditandatangani")
    if st.button("Lepaskan kantong", type="primary", icon=":material/emergency:"):
        if U.act(lambda: S.emergency_release(me, request_id, unit_id, dpjp=dpjp, reason=reason,
                                             authorization_confirmed=confirmed),
                 f"{unit_id} dilepas darurat — siap dikeluarkan; crossmatch paralel menunggu")[0]:
            st.rerun()


# ==========================================================================
# DISTRIBUSI
# ==========================================================================
DIST_SQL = """SELECT u.*, r.id AS request_id, r.priority, r.service_unit, p.name AS patient_name, p.mrn
              FROM blood_units u JOIN blood_requests r ON r.id = u.allocated_request_id
              JOIN patients p ON p.id = r.patient_id"""


def page_distribusi() -> None:
    me = _me()
    U.page_title("Distribusi / pengeluaran darah",
                 "Wajib scan QR kantong + checklist verifikasi. Kantong karantina, kedaluwarsa, atau recall otomatis ditolak.",
                 "Operasional")
    ready = S.fetch_all(DIST_SQL + " WHERE u.status = ? ORDER BY CASE r.priority WHEN 'CITO' THEN 0 ELSE 1 END, u.expiry_date",
                        (S.SIAP,))
    for row in ready:
        row["gol"] = f'{row["abo"]}{row["rhesus"]} {row["component"]}'
        row["pasien"] = f'{row["patient_name"]} ({row["mrn"]})'
        row["cek"] = U.issue_block_reason(row) or "OK"
    left, right = st.columns([3, 2])
    with left:
        with U.panel("ds_ready", f"Siap dikeluarkan ({len(ready)})", "Pilih kantong lalu klik Keluarkan"):
            selected = U.table(ready, {"unit_id": "ID unit", "gol": "Kantong", "request_id": "Permintaan", "priority": "Prior.",
                                       "pasien": "Pasien", "service_unit": "Tujuan", "expiry_date": "Kedaluwarsa", "cek": "Cek sistem"},
                               key="ds_tbl", select=True, empty="Belum ada kantong Siap keluar.")
            if selected:
                U.unit_card(selected)
                if S.can(me, "unit.issue"):
                    if st.button("Keluarkan kantong ini", type="primary", icon=":material/qr_code_scanner:"):
                        _issue_dialog(selected["unit_id"])
                else:
                    st.caption("Hanya Petugas BDRS yang dapat mengeluarkan darah.")
    with right:
        with U.panel("ds_check", "Cek cepat kantong", "Scan kantong apa pun untuk melihat apakah boleh dikeluarkan"):
            scanned = U.scan_widget("ds_quick")
            if scanned:
                unit = S.find_unit(scanned)
                if unit is None:
                    st.error("Kantong tidak ditemukan.")
                else:
                    U.unit_card(unit)
                    reason = U.issue_block_reason(unit)
                    if reason:
                        U.banner(f"<b>DITOLAK:</b> {esc(reason)}", "red")
                    else:
                        U.banner("<b>Boleh dikeluarkan</b> — lanjutkan dengan tombol Keluarkan.", "green")
    with U.panel("ds_hist", "Pengeluaran 7 hari terakhir"):
        rows = S.build_report(S.REPORT_TYPES[2], S.today() - timedelta(days=6), S.today())
        U.table(list(reversed(rows)), {key: key for key in (rows[0] if rows else {})}, key="ds_hist_tbl")


@st.dialog("Keluarkan darah — scan & verifikasi", width="large")
def _issue_dialog(unit_id: str) -> None:
    me = _me()
    unit = S.fetch_one(DIST_SQL + " WHERE u.unit_id = ?", (unit_id,))
    U.unit_card(unit)
    U.kv([("Permintaan", esc(unit["request_id"])), ("Pasien", f'{esc(unit["patient_name"])} · RM {esc(unit["mrn"])}'),
          ("Tujuan", esc(unit["service_unit"]))])
    st.markdown("**1. Scan QR pada kantong fisik**")
    scanned = U.scan_widget(f"iss_{unit_id}")
    if scanned:
        if scanned == unit_id:
            U.banner(f"ID cocok: <b>{esc(scanned)}</b>", "green")
        else:
            U.banner(f"<b>ID tidak cocok</b> ({esc(scanned)}) — periksa kembali kantong yang diambil.", "red")
    st.markdown("**2. Checklist verifikasi**")
    checks = U.checklist(S.ISSUE_CHECKLIST, f"isc_{unit_id}")
    st.checkbox("Belum kedaluwarsa (dicek otomatis oleh sistem)", value=not S.is_expired(unit), disabled=True)
    st.markdown("**3. Serah terima**")
    receiver = st.text_input("Nama petugas ruangan yang menerima *")
    notes = st.text_input("Catatan")
    if st.button("Keluarkan darah", type="primary", icon=":material/outbox:", disabled=not scanned):
        if U.act(lambda: S.issue_unit(me, unit_id, scanned_id=scanned, checklist=checks, receiver_name=receiver, notes=notes),
                 lambda ds: f"{unit_id} dikeluarkan ({ds})")[0]:
            st.rerun()


# ==========================================================================
# SERAH TERIMA & TRANSFUSI (ruangan)
# ==========================================================================
def page_transfusi() -> None:
    me = _me()
    scope = U.ward_unit(me)
    settings = S.get_settings()
    U.page_title("Serah terima & transfusi",
                 "Verifikasi dua petugas di sisi pasien, pantau tanda vital, kembalikan kantong yang tidak dipakai",
                 "Ruangan")
    sql = """SELECT u.*, d.id AS ds_id, d.request_id, d.service_unit AS ds_unit, d.issued_at, d.received_by_name,
                    p.name AS patient_name, p.mrn,
                    (SELECT t.id FROM transfusions t WHERE t.unit_id = u.unit_id AND t.status = 'Berjalan') AS tx_id,
                    (SELECT t.started_at FROM transfusions t WHERE t.unit_id = u.unit_id AND t.status = 'Berjalan') AS tx_start
             FROM blood_units u JOIN distributions d ON d.unit_id = u.unit_id AND d.outcome = 'Dikeluarkan'
             JOIN blood_requests r ON r.id = d.request_id JOIN patients p ON p.id = r.patient_id
             WHERE u.status = ?"""
    params: list = [S.DIKELUARKAN]
    if scope:
        sql += " AND d.service_unit = ?"
        params.append(scope)
    units = S.fetch_all(sql + " ORDER BY d.issued_at", params)
    with U.panel("tx_units", f"Kantong di ruangan ({len(units)})"):
        if not units:
            st.caption("Tidak ada kantong yang sedang berada di ruangan.")
        for unit in units:
            minutes = int((S.now() - S.parse_ts(unit["issued_at"])).total_seconds() // 60)
            with st.container(border=True):
                cols = st.columns([4, 3, 2.4], vertical_alignment="center")
                with cols[0]:
                    U.unit_card(unit)
                with cols[1]:
                    state = chip(f"Transfusi berjalan sejak {U.fmt_time(unit['tx_start'])}", "blue") if unit["tx_id"] \
                        else chip(f"Belum dimulai · {minutes} menit sejak keluar",
                                  "red" if minutes > settings["max_out_of_storage_minutes"] else "amber")
                    md(f'<b>{esc(unit["patient_name"])}</b> · RM {esc(unit["mrn"])}<div class="li-sub">{esc(unit["request_id"])} · '
                       f'{esc(unit["ds_unit"])} · diterima {esc(unit["received_by_name"])}</div>{state}')
                    if unit["recall_flag"]:
                        U.banner("<b>RECALL:</b> jangan ditransfusikan — kembalikan ke BDRS.", "red")
                with cols[2]:
                    _transfusion_buttons(me, unit, minutes)
    sql = """SELECT t.*, d.service_unit, p.name AS patient_name FROM transfusions t
             JOIN distributions d ON d.unit_id = t.unit_id AND d.request_id = t.request_id
             JOIN blood_requests r ON r.id = t.request_id JOIN patients p ON p.id = r.patient_id"""
    with U.panel("tx_hist", "Riwayat transfusi"):
        rows = S.fetch_all(sql + (" WHERE d.service_unit = ?" if scope else "") + " ORDER BY t.started_at DESC LIMIT 100",
                           (scope,) if scope else ())
        U.table(rows, {"id": "ID", "unit_id": "Unit", "patient_name": "Pasien", "service_unit": "Unit layanan",
                       "nurse": "Perawat", "second_verifier": "Verifikator 2", "started_at": "Mulai",
                       "finished_at": "Selesai", "status": "Status"}, key="tx_hist_tbl",
                formatters={"started_at": U.fmt_time, "finished_at": U.fmt_time})


def _transfusion_buttons(me: dict, unit: dict, minutes: int) -> None:
    uid = unit["unit_id"]
    if unit["tx_id"]:
        if S.can(me, "transfusion.record") and st.button("Selesai transfusi", key=f"tf_{uid}", type="primary", width="stretch"):
            _finish_tx_dialog(uid)
        if S.can(me, "reaction.report") and st.button("Laporkan reaksi", key=f"rx_{uid}", icon=":material/warning:",
                                                      width="stretch"):
            _reaction_dialog(uid)
    else:
        if S.can(me, "transfusion.record") and not unit["recall_flag"] and \
                st.button("Mulai transfusi", key=f"ts_{uid}", type="primary", width="stretch"):
            _start_tx_dialog(uid)
        if S.can(me, "unit.return") and st.button("Kembalikan ke BDRS", key=f"rt_{uid}", width="stretch"):
            _return_dialog(uid, minutes)


@st.dialog("Mulai transfusi — verifikasi sisi pasien", width="large")
def _start_tx_dialog(unit_id: str) -> None:
    me = _me()
    unit = S.find_unit(unit_id)
    request = _request(unit["allocated_request_id"])
    U.unit_card(unit)
    U.kv([("Pasien", f'{esc(request["patient_name"])} · RM {esc(request["mrn"])}'),
          ("Golongan pasien", esc(f'{request["abo"]}{request["rhesus"]}'))])
    st.markdown("**1. Scan QR kantong**")
    scanned = U.scan_widget(f"tx_{unit_id}")
    if scanned and scanned != unit_id:
        U.banner("ID kantong tidak cocok dengan kantong yang dipilih.", "red")
    st.markdown("**2. Verifikasi dua petugas di sisi pasien**")
    identity = st.radio("Identitas pasien (gelang), formulir, dan label kantong", ["Cocok", "Tidak cocok"], horizontal=True)
    second = st.text_input("Nama petugas kedua yang ikut memverifikasi *")
    vitals = U.vitals_input(f"pre_{unit_id}", "3. Tanda vital sebelum transfusi")
    notes = st.text_input("Catatan")
    if st.button("Mulai transfusi", type="primary", disabled=not scanned):
        ok, result = U.act(lambda: S.start_transfusion(me, unit_id, scanned_id=scanned, identity_ok=identity == "Cocok",
                                                       second_verifier=second, vitals_pre=vitals, notes=notes),
                           lambda r: "Transfusi DITAHAN — identitas tidak cocok, BDRS sudah diberi tahu" if r == "mismatch"
                           else f"Transfusi dimulai ({r}) — pantau 15 menit pertama")
        if ok:
            st.rerun()


@st.dialog("Selesai transfusi", width="large")
def _finish_tx_dialog(unit_id: str) -> None:
    me = _me()
    U.unit_card(S.find_unit(unit_id))
    v15 = U.vitals_input(f"v15_{unit_id}", "Tanda vital 15 menit pertama")
    post = U.vitals_input(f"post_{unit_id}", "Tanda vital sesudah transfusi")
    notes = st.text_input("Catatan")
    st.caption("Bila muncul reaksi, tutup jendela ini dan gunakan tombol Laporkan reaksi.")
    if st.button("Simpan — transfusi selesai tanpa reaksi", type="primary"):
        if U.act(lambda: S.finish_transfusion(me, unit_id, vitals_15=v15, vitals_post=post, notes=notes),
                 f"{unit_id} selesai ditransfusikan")[0]:
            st.rerun()


@st.dialog("Laporkan reaksi transfusi", width="large")
def _reaction_dialog(unit_id: str) -> None:
    me = _me()
    U.banner("<b>Hentikan transfusi segera</b>, pertahankan akses IV, panggil dokter, lalu periksa ulang identitas "
             "pasien & kantong oleh dua petugas. Kirim kantong dan sampel pasca-transfusi ke BDRS.", "red")
    U.unit_card(S.find_unit(unit_id))
    symptoms = st.text_area("Gejala yang muncul *", placeholder="mis. menggigil, demam 38,5 °C, urtikaria, sesak")
    severity = st.radio("Derajat", S.REACTION_SEVERITY, horizontal=True)
    actions = st.text_area("Tindakan yang sudah dilakukan")
    two_staff = st.checkbox("Identitas pasien & kantong sudah diperiksa ulang oleh dua petugas")
    if st.button("Kirim laporan ke BDRS", type="primary", icon=":material/send:"):
        if U.act(lambda: S.report_reaction(me, unit_id, symptoms=symptoms, severity=severity, actions_taken=actions,
                                           two_staff_check=two_staff), lambda rx: f"Laporan {rx} terkirim — transfusi dihentikan")[0]:
            st.rerun()


@st.dialog("Kembalikan kantong ke BDRS", width="medium")
def _return_dialog(unit_id: str, minutes: int) -> None:
    me = _me()
    limit = S.get_settings()["max_out_of_storage_minutes"]
    U.unit_card(S.find_unit(unit_id))
    reason = st.selectbox("Alasan", ["Transfusi batal (kebutuhan klinis selesai)", "Pasien pulang", "Pasien meninggal",
                                     "Order dibatalkan dokter", "Recall dari UTD", "Lainnya"])
    if reason == "Lainnya":
        reason = st.text_input("Alasan lain *")
    minutes_out = st.number_input("Lama di luar penyimpanan (menit)", 0, 10_000, minutes)
    if minutes_out > limit:
        U.banner(f"Melewati batas {limit} menit — kantong tidak bisa kembali ke stok dan akan diajukan pemusnahan.", "amber")
    condition = st.checkbox("Kondisi kantong baik (segel utuh, rantai dingin terjaga)")
    notes = st.text_input("Catatan")
    if st.button("Kembalikan", type="primary"):
        if U.act(lambda: S.return_unit(me, unit_id, reason=reason or "", minutes_out=int(minutes_out),
                                       condition_ok=condition, notes=notes), f"{unit_id} dikembalikan ke BDRS")[0]:
            st.rerun()


# ==========================================================================
# PENGEMBALIAN & PEMUSNAHAN
# ==========================================================================
def page_pemusnahan() -> None:
    me = _me()
    U.page_title("Pengembalian & pemusnahan",
                 "Cek ulang kantong yang kembali, ajukan pemusnahan / retur, dan persetujuan Kepala Bank Darah",
                 "Operasional")
    returned = S.fetch_all(
        """SELECT u.*, d.minutes_out, d.condition_ok, d.return_reason, d.service_unit AS from_unit FROM blood_units u
           LEFT JOIN distributions d ON d.id = (SELECT id FROM distributions WHERE unit_id = u.unit_id ORDER BY issued_at DESC LIMIT 1)
           WHERE u.status = ? AND NOT EXISTS (SELECT 1 FROM disposals x WHERE x.unit_id = u.unit_id AND x.status = 'Menunggu persetujuan')
           AND NOT EXISTS (SELECT 1 FROM returns_to_utd x WHERE x.unit_id = u.unit_id AND x.status = 'Menunggu persetujuan UTD')""",
        (S.DIKEMBALIKAN,))
    candidates = S.disposal_candidates()
    waiting = S.fetch_all(
        """SELECT d.*, u.abo || u.rhesus AS gol, u.component, u.expiry_date, u.status AS unit_status FROM disposals d
           JOIN blood_units u ON u.unit_id = d.unit_id WHERE d.status = 'Menunggu persetujuan' ORDER BY d.requested_at""")
    tabs = st.tabs([f"Cek ulang kantong kembali ({len(returned)})", f"Kandidat pemusnahan / retur ({len(candidates)})",
                    f"Persetujuan pemusnahan ({len(waiting)})", "Riwayat"])
    with tabs[0]:
        _recheck_tab(me, returned)
    with tabs[1]:
        _candidates_tab(me, candidates)
    with tabs[2]:
        _approval_tab(me, waiting)
    with tabs[3]:
        rows = S.build_report(S.REPORT_TYPES[4], S.today() - timedelta(days=90), S.today())
        U.table(rows, {key: key for key in (rows[0] if rows else {})}, key="dp_hist")


def _recheck_tab(me: dict, returned: list[dict]) -> None:
    limit = S.get_settings()["max_out_of_storage_minutes"]
    if not returned:
        st.caption("Tidak ada kantong yang menunggu cek ulang.")
    for unit in returned:
        with U.panel(f"rc_{unit['unit_id']}"):
            cols = st.columns([4, 3])
            with cols[0]:
                U.unit_card(unit)
            over = (unit["minutes_out"] or 0) > limit or unit["condition_ok"] == 0
            with cols[1]:
                md(f'Dari <b>{esc(unit["from_unit"] or "-")}</b> · {esc(unit["return_reason"] or "-")}'
                   f'<div class="li-sub">{unit["minutes_out"] or 0} menit di luar penyimpanan (batas {limit}) · kondisi '
                   f'{"baik" if unit["condition_ok"] else "tidak baik"}</div>')
                if over or unit["recall_flag"] or S.is_expired(unit):
                    U.banner("Tidak boleh kembali ke stok — ajukan pemusnahan atau retur.", "red")
            if S.can(me, "unit.recheck") and not (over or unit["recall_flag"] or S.is_expired(unit)):
                with st.form(f"rcf_{unit['unit_id']}"):
                    checks = U.checklist(S.RECHECK_CHECKLIST, f"rck_{unit['unit_id']}")
                    locations = [loc for loc in S.LOCATIONS if loc != S.QUARANTINE_LOCATION]
                    location = st.selectbox("Kembalikan ke lokasi", locations,
                                            index=locations.index(S.DEFAULT_LOCATION[unit["component"]]))
                    notes = st.text_input("Catatan")
                    if st.form_submit_button("Lolos cek ulang — kembali ke stok", type="primary"):
                        if U.act(lambda: S.recheck_unit(me, unit["unit_id"], checklist=checks, location=location, notes=notes),
                                 f"{unit['unit_id']} kembali Tersedia")[0]:
                            st.rerun()


def _candidates_tab(me: dict, candidates: list[dict]) -> None:
    for row in candidates:
        row["gol"] = f'{row["abo"]}{row["rhesus"]}'
        row["alasan"] = ("Recall" if row["recall_flag"] else "Kedaluwarsa" if S.is_expired(row) else row["status"])
    selected = U.table(candidates, {"unit_id": "ID unit", "bag_number": "No. kantong", "gol": "Gol.", "component": "Komp.",
                                    "status": "Status", "expiry_date": "Kedaluwarsa", "alasan": "Dasar", "supplier": "UTD"},
                       key="dp_cand", select=True, empty="Tidak ada kandidat pemusnahan.")
    if not selected:
        return
    cols = st.columns(2)
    with cols[0]:
        with U.panel("dp_form", "Ajukan pemusnahan", "Perlu persetujuan Kepala Bank Darah"):
            if not S.can(me, "disposal.propose"):
                st.caption("Hanya Petugas BDRS yang dapat mengajukan.")
            else:
                with st.form(f"dpf_{selected['unit_id']}"):
                    reason = st.text_input("Alasan *", value={"Recall": "Recall dari UTD", "Kedaluwarsa": "Kedaluwarsa"}
                                           .get(selected["alasan"], f"{selected['status']}"))
                    report = st.text_input("No. berita acara *", placeholder="BA/BDRS/2026/…")
                    witness = st.text_input("Saksi *")
                    method = st.selectbox("Metode", S.DISPOSAL_METHODS)
                    if st.form_submit_button("Ajukan pemusnahan", type="primary"):
                        if U.act(lambda: S.propose_disposal(me, selected["unit_id"], reason=reason, report_number=report,
                                                            witness=witness, method=method),
                                 lambda dp: f"{dp} diajukan — menunggu persetujuan Kepala")[0]:
                            st.rerun()
    with cols[1]:
        if selected["status"] in (S.TIDAK_LAYAK, S.DIBLOKIR, S.DIKEMBALIKAN):
            with U.panel("rt_form", "Ajukan retur ke UTD", "Kantong dikembalikan ke UTD asal (perlu persetujuan UTD)"):
                if not S.can(me, "retur.create"):
                    st.caption("Hanya Petugas BDRS yang dapat mengajukan.")
                else:
                    with st.form(f"rtf_{selected['unit_id']}"):
                        reason = st.text_input("Alasan retur *")
                        report = st.text_input("No. dokumen (opsional)")
                        if st.form_submit_button("Ajukan retur"):
                            if U.act(lambda: S.create_return(me, selected["unit_id"], reason=reason, report_number=report),
                                     lambda rt: f"Retur {rt} diajukan ke {selected['supplier']}")[0]:
                                st.rerun()


def _approval_tab(me: dict, waiting: list[dict]) -> None:
    if not waiting:
        st.caption("Tidak ada pengajuan pemusnahan.")
    for row in waiting:
        with U.panel(f"ap_{row['id']}"):
            cols = st.columns([5, 3], vertical_alignment="center")
            cols[0].markdown(
                f'<b>{esc(row["id"])}</b> · {esc(row["unit_id"])} ({esc(row["gol"])} {esc(row["component"])}, ED {fmt_date(row["expiry_date"])})'
                f'<div class="li-sub">{esc(row["reason"])} · BA {esc(row["report_number"])} · saksi {esc(row["witness"])} · '
                f'{esc(row["method"])} · diajukan {esc(row["requested_by"])} {U.fmt_time(row["requested_at"])}</div>',
                unsafe_allow_html=True)
            if S.can(me, "disposal.approve"):
                with cols[1]:
                    note = st.text_input("Catatan / alasan tolak", key=f"apn_{row['id']}", label_visibility="collapsed",
                                         placeholder="Catatan (wajib bila menolak)")
                    b = st.columns(2)
                    if b[0].button("Setujui", key=f"apy_{row['id']}", type="primary", width="stretch"):
                        if U.act(lambda: S.decide_disposal(me, row["id"], approve=True, note=note), f"{row['unit_id']} dimusnahkan")[0]:
                            st.rerun()
                    if b[1].button("Tolak", key=f"apx_{row['id']}", width="stretch"):
                        if U.act(lambda: S.decide_disposal(me, row["id"], approve=False, note=note), "Pengajuan ditolak")[0]:
                            st.rerun()
            else:
                cols[1].caption("Menunggu persetujuan Kepala Bank Darah.")


# ==========================================================================
# HEMOVIGILANS
# ==========================================================================
def page_hemovigilans() -> None:
    me = _me()
    scope = U.ward_unit(me)
    U.page_title("Hemovigilans", "Laporan reaksi transfusi dan investigasi BDRS", "Operasional")
    sql = """SELECT x.*, p.name AS patient_name, p.mrn FROM reactions x JOIN blood_requests r ON r.id = x.request_id
             JOIN patients p ON p.id = r.patient_id"""
    rows = S.fetch_all(sql + (" WHERE x.service_unit = ?" if scope else "") + " ORDER BY x.reported_at DESC",
                       (scope,) if scope else ())
    if scope:
        st.caption("Reaksi baru dilaporkan dari menu Serah terima & transfusi (tombol Laporkan reaksi).")
    left, right = st.columns([3, 2])
    with left:
        selected = U.table(rows, {"id": "ID", "reported_at": "Waktu", "unit_id": "Unit", "patient_name": "Pasien",
                                  "service_unit": "Unit layanan", "severity": "Derajat", "status": "Status",
                                  "classification": "Klasifikasi"}, key="hv_tbl", select=True,
                           empty="Belum ada laporan reaksi.", formatters={"reported_at": U.fmt_time})
    with right:
        with U.panel("hv_detail", "Detail & investigasi"):
            if not selected:
                st.caption("Pilih laporan.")
                return
            md(f'<b>{esc(selected["id"])}</b> {chip(selected["severity"])} {chip(selected["status"])}')
            U.kv([("Pasien", f'{esc(selected["patient_name"])} · RM {esc(selected["mrn"])}'),
                  ("Unit / kantong", esc(selected["unit_id"])), ("Dilaporkan", f'{fmt_dt(selected["reported_at"])} · {esc(selected["reported_by"])}'),
                  ("Gejala", esc(selected["symptoms"])), ("Tindakan", esc(selected["actions"] or "-")),
                  ("Klasifikasi", esc(selected["classification"] or "-")), ("Imputabilitas", esc(selected["imputability"] or "-")),
                  ("Dilaporkan ke UTD", "Ya" if selected["reported_to_utd"] else "Tidak"),
                  ("Kesimpulan", esc(selected["conclusion"] or "-"))])
            if selected["status"] == "Dilaporkan" and S.can(me, "reaction.review"):
                with st.form(f"hv_{selected['id']}"):
                    st.markdown("**Investigasi BDRS** — clerical check, uji ulang golongan & crossmatch, DAT")
                    classification = st.selectbox("Klasifikasi", S.REACTION_CLASSES)
                    imputability = st.selectbox("Imputabilitas", S.IMPUTABILITY)
                    reported = st.checkbox("Laporkan ke UTD asal (kemungkinan terkait donor/komponen)")
                    conclusion = st.text_area("Kesimpulan *")
                    if st.form_submit_button("Tutup investigasi", type="primary"):
                        if U.act(lambda: S.review_reaction(me, selected["id"], classification=classification,
                                                           imputability=imputability, reported_to_utd=reported,
                                                           conclusion=conclusion), "Investigasi ditutup")[0]:
                            st.rerun()


# ==========================================================================
# PASOKAN UTD (sisi BDRS)
# ==========================================================================
def page_pasokan() -> None:
    me = _me()
    U.page_title("Pasokan UTD PMI", "Permintaan stok ke UTD, kiriman (manifest), retur, dan recall", "Operasional")
    threshold = S.get_settings()["low_stock_threshold"]
    low = [f"{group} ({count})" for group, count in S.stock_by_group().items() if count <= threshold]
    if low:
        U.banner(f"<b>Stok menipis / habis:</b> {esc(', '.join(low))} — pertimbangkan permintaan stok ke UTD.", "amber")
    tabs = st.tabs(["Permintaan stok", "Kiriman / manifest", "Retur ke UTD", "Recall dari UTD"])
    with tabs[0]:
        cols = st.columns([2, 3])
        with cols[0]:
            with U.panel("sr_form", "Minta stok ke UTD"):
                if not S.can(me, "supply.request"):
                    st.caption("Peran Anda hanya dapat melihat.")
                else:
                    with st.form("sr_new"):
                        supplier = st.selectbox("UTD tujuan", S.SUPPLIERS)
                        c = st.columns(3)
                        abo = c[0].selectbox("ABO", S.ABO_GROUPS)
                        rh = c[1].selectbox("Rh", S.RHESUS)
                        component = c[2].selectbox("Komponen", list(S.COMPONENTS), index=1)
                        c = st.columns(2)
                        quantity = c[0].number_input("Jumlah", 1, 100, 4)
                        priority = c[1].radio("Prioritas", S.PRIORITIES, horizontal=True)
                        notes = st.text_input("Catatan")
                        if st.form_submit_button("Kirim permintaan stok", type="primary"):
                            if U.act(lambda: S.create_supply_request(me, supplier=supplier, abo=abo, rhesus=rh, component=component,
                                                                     quantity=int(quantity), priority=priority, notes=notes),
                                     lambda sr: f"{sr} terkirim ke {supplier}")[0]:
                                st.rerun()
        with cols[1]:
            rows = S.fetch_all("SELECT *, abo || rhesus || ' ' || component AS kebutuhan FROM supply_requests ORDER BY created_at DESC")
            U.table(rows, {"id": "ID", "created_at": "Diajukan", "supplier": "UTD", "kebutuhan": "Kebutuhan", "quantity": "Jml",
                           "priority": "Prior.", "status": "Status", "response_note": "Tanggapan UTD"}, key="sr_tbl",
                    formatters={"created_at": U.fmt_time})
    with tabs[1]:
        rows = S.fetch_all("""SELECT m.*, (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id) AS n
                              FROM manifests m ORDER BY sent_at DESC""")
        U.table(rows, {"id": "ID", "sent_at": "Dikirim", "supplier": "UTD", "n": "Kantong", "document_number": "Surat jalan",
                       "courier": "Kurir", "status": "Status", "received_by": "Diterima oleh", "transport_temp": "Suhu (°C)"},
                key="mf_tbl", formatters={"sent_at": U.fmt_time})
        if any(row["status"] == "Dalam pengiriman" for row in rows) and U.has_page("penerimaan"):
            if st.button("Terima kiriman di menu Penerimaan", icon=":material/inventory:"):
                U.go("penerimaan")
    with tabs[2]:
        U.table(S.fetch_all("SELECT * FROM returns_to_utd ORDER BY created_at DESC"),
                {"id": "ID", "created_at": "Diajukan", "supplier": "UTD", "bag_number": "No. kantong", "unit_id": "Unit",
                 "reason": "Alasan", "status": "Status", "decision_note": "Catatan UTD"}, key="rt_tbl",
                formatters={"created_at": U.fmt_time})
    with tabs[3]:
        _recall_list(S.fetch_all("SELECT * FROM recalls ORDER BY issued_at DESC"))


def _recall_list(recalls: list[dict]) -> None:
    if not recalls:
        st.caption("Belum ada recall.")
    for recall in recalls:
        affected = json.loads(recall["affected"] or "[]")
        with U.panel(f"rc_{recall['id']}"):
            md(f'<b>{esc(recall["id"])}</b> · {esc(recall["supplier"])} · {U.fmt_time(recall["issued_at"])} · '
               f'{len(affected)} unit terdampak<div class="li-sub">{esc(recall["reason"])} · donor {esc(recall["donor_code"] or "-")}'
               f' · kantong {esc(recall["bag_numbers"] or "-")}</div>')
            U.table(affected, {"unit_id": "Unit", "bag_number": "No. kantong", "status_before": "Status saat recall",
                               "action": "Tindakan sistem"}, key=f"rca_{recall['id']}", empty="Tidak ada unit di RS.")


# ==========================================================================
# UTD PMI
# ==========================================================================
def page_pmi_permintaan() -> None:
    me = _me()
    supplier = me["service_unit"]
    U.page_title("Permintaan stok dari BDRS", f"{supplier} · tanggapi permintaan lalu kirim dengan manifest", "UTD PMI")
    rows = S.fetch_all("SELECT *, abo || rhesus || ' ' || component AS kebutuhan FROM supply_requests WHERE supplier = ? "
                       "ORDER BY CASE status WHEN 'Menunggu UTD' THEN 0 WHEN 'Diproses UTD' THEN 1 ELSE 2 END, created_at DESC",
                       (supplier,))
    left, right = st.columns([3, 2])
    with left:
        selected = U.table(rows, {"id": "ID", "created_at": "Diajukan", "kebutuhan": "Kebutuhan", "quantity": "Jml",
                                  "priority": "Prior.", "status": "Status", "created_by": "Pemohon"}, key="psr_tbl", select=True,
                           empty="Belum ada permintaan stok.", formatters={"created_at": U.fmt_time})
    with right:
        with U.panel("psr_detail", "Tanggapan"):
            if not selected:
                st.caption("Pilih permintaan.")
                return
            md(f'<b>{esc(selected["id"])}</b> {chip(selected["status"])} {chip(selected["priority"])}'
               f'<div class="li-sub">{esc(selected["kebutuhan"])} × {selected["quantity"]} · {esc(selected["notes"] or "")}</div>')
            if selected["status"] == "Menunggu UTD" and S.can(me, "supply.respond"):
                note = st.text_input("Catatan (wajib bila menolak)", key=f"psn_{selected['id']}")
                c = st.columns(2)
                if c[0].button("Terima & proses", type="primary", key=f"psa_{selected['id']}", width="stretch"):
                    if U.act(lambda: S.respond_supply_request(me, selected["id"], accept=True, note=note), "Permintaan diproses")[0]:
                        st.rerun()
                if c[1].button("Tolak", key=f"psx_{selected['id']}", width="stretch"):
                    if U.act(lambda: S.respond_supply_request(me, selected["id"], accept=False, note=note), "Permintaan ditolak")[0]:
                        st.rerun()
            if selected["status"] in ("Menunggu UTD", "Diproses UTD") and S.can(me, "manifest.create"):
                if st.button("Buat manifest pengiriman", icon=":material/local_shipping:"):
                    st.session_state["manifest_for"] = selected["id"]
                    U.go("pmi_manifest")


def page_pmi_manifest() -> None:
    me = _me()
    supplier = me["service_unit"]
    U.page_title("Manifest pengiriman", f"{supplier} · daftar kantong yang dikirim ke BDRS rumah sakit", "UTD PMI")
    open_requests = S.fetch_all("SELECT * FROM supply_requests WHERE supplier = ? AND status IN ('Menunggu UTD', 'Diproses UTD') "
                                "ORDER BY created_at", (supplier,))
    options = ["(tanpa permintaan)"] + [row["id"] for row in open_requests]
    preset = st.session_state.pop("manifest_for", None)
    with U.panel("mf_new", "Input manifest baru", "Isi baris per kantong; nomor kantong harus unik"):
        c = st.columns(3)
        request_id = c[0].selectbox("Untuk permintaan stok", options, index=options.index(preset) if preset in options else 0,
                                    format_func=lambda rid: rid if rid.startswith("(") else
                                    (lambda r: f'{r["id"]} · {r["abo"]}{r["rhesus"]} {r["component"]} × {r["quantity"]}')(
                                        next(x for x in open_requests if x["id"] == rid)))
        courier = c[1].text_input("Kurir *", "Kurir UTD")
        document = c[2].text_input("No. surat jalan *", f"SJ/UTD/{S.now():%m%d%H%M}")
        sr = next((row for row in open_requests if row["id"] == request_id), None)
        rows_default = sr["quantity"] if sr else 3
        base = {"abo": sr["abo"] if sr else "O", "rhesus": sr["rhesus"] if sr else "+", "component": sr["component"] if sr else "PRC"}
        seed_key = f"mf_seed_{request_id}"
        frame = pd.DataFrame([{
            "bag_number": f"U{S.now():%y%m%d}{index + 1:03d}", "donor_code": "", **base,
            "volume_ml": S.VOLUME[base["component"]], "collection_date": S.today() - timedelta(days=1),
            "expiry_date": S.today() - timedelta(days=1) + timedelta(days=S.SHELF_LIFE_DAYS[base["component"]]),
        } for index in range(rows_default)])
        edited = st.data_editor(frame, key=seed_key, num_rows="dynamic", hide_index=True, column_config={
            "bag_number": st.column_config.TextColumn("No. kantong", required=True),
            "donor_code": st.column_config.TextColumn("Kode donor"),
            "abo": st.column_config.SelectboxColumn("ABO", options=S.ABO_GROUPS, required=True),
            "rhesus": st.column_config.SelectboxColumn("Rh", options=S.RHESUS, required=True),
            "component": st.column_config.SelectboxColumn("Komponen", options=list(S.COMPONENTS), required=True),
            "volume_ml": st.column_config.NumberColumn("mL", min_value=1, max_value=1000, required=True),
            "collection_date": st.column_config.DateColumn("Tgl ambil", format="DD/MM/YYYY", required=True),
            "expiry_date": st.column_config.DateColumn("Kedaluwarsa", format="DD/MM/YYYY", required=True),
        })
        notes = st.text_input("Catatan")
        if st.button("Kirim manifest", type="primary", icon=":material/local_shipping:", disabled=not S.can(me, "manifest.create")):
            items = [row for row in edited.to_dict("records") if str(row.get("bag_number") or "").strip()]
            if U.act(lambda: S.create_manifest(me, items=items, courier=courier, document_number=document,
                                               supply_request_id=sr["id"] if sr else None, notes=notes),
                     lambda mf: f"Manifest {mf} dikirim — BDRS mendapat notifikasi")[0]:
                st.rerun()
    with U.panel("mf_list", "Riwayat manifest"):
        rows = S.fetch_all("""SELECT m.*, (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id) AS n,
                                     (SELECT COUNT(*) FROM manifest_items i WHERE i.manifest_id = m.id AND i.status = 'Ditolak') AS rej
                              FROM manifests m WHERE supplier = ? ORDER BY sent_at DESC""", (supplier,))
        selected = U.table(rows, {"id": "ID", "sent_at": "Dikirim", "supply_request_id": "Permintaan", "n": "Kantong",
                                  "rej": "Ditolak RS", "status": "Status", "received_by": "Diterima oleh", "received_at": "Diterima"},
                           key="pmf_tbl", select=True, formatters={"sent_at": U.fmt_time, "received_at": U.fmt_time})
        if selected:
            U.table(S.fetch_all("SELECT * FROM manifest_items WHERE manifest_id = ?", (selected["id"],)),
                    {"bag_number": "No. kantong", "donor_code": "Donor", "abo": "ABO", "rhesus": "Rh", "component": "Komp.",
                     "expiry_date": "Kedaluwarsa", "status": "Status", "unit_id": "ID unit RS", "reject_reason": "Alasan tolak"},
                    key="pmf_items")


def page_pmi_retur() -> None:
    me = _me()
    supplier = me["service_unit"]
    U.page_title("Retur & recall", f"{supplier} · keputusan retur dari RS dan penerbitan recall", "UTD PMI")
    tabs = st.tabs(["Retur dari RS", "Terbitkan recall", "Riwayat recall"])
    with tabs[0]:
        rows = S.fetch_all("SELECT * FROM returns_to_utd WHERE supplier = ? ORDER BY CASE status WHEN 'Menunggu persetujuan UTD' "
                           "THEN 0 ELSE 1 END, created_at DESC", (supplier,))
        for row in [r for r in rows if r["status"] == "Menunggu persetujuan UTD"]:
            with U.panel(f"prt_{row['id']}"):
                cols = st.columns([5, 3], vertical_alignment="center")
                cols[0].markdown(f'<b>{esc(row["id"])}</b> · kantong {esc(row["bag_number"])} {chip(row["status"])}'
                                 f'<div class="li-sub">{esc(row["reason"])} · {esc(row["created_by"])} {U.fmt_time(row["created_at"])}</div>',
                                 unsafe_allow_html=True)
                if S.can(me, "retur.confirm"):
                    with cols[1]:
                        note = st.text_input("Catatan", key=f"prn_{row['id']}", label_visibility="collapsed",
                                             placeholder="Catatan (wajib bila menolak)")
                        b = st.columns(2)
                        if b[0].button("Setujui", key=f"pry_{row['id']}", type="primary", width="stretch"):
                            if U.act(lambda: S.decide_return(me, row["id"], approve=True, note=note), "Retur disetujui")[0]:
                                st.rerun()
                        if b[1].button("Tolak", key=f"prx_{row['id']}", width="stretch"):
                            if U.act(lambda: S.decide_return(me, row["id"], approve=False, note=note), "Retur ditolak")[0]:
                                st.rerun()
        U.table(rows, {"id": "ID", "created_at": "Diajukan", "bag_number": "No. kantong", "reason": "Alasan", "status": "Status",
                       "decided_by": "Diputuskan", "decision_note": "Catatan"}, key="prt_tbl",
                formatters={"created_at": U.fmt_time})
    with tabs[1]:
        U.banner("Recall memblokir semua kantong terkait di RS (stok & karantina), meminta ruangan menahan kantong yang sudah "
                 "dikeluarkan, dan memicu telusur pasien (lookback) untuk kantong yang sudah ditransfusikan.", "amber")
        with st.form("recall_form"):
            reason = st.text_area("Alasan recall *", placeholder="mis. hasil uji saring susulan reaktif pada donor")
            c = st.columns(2)
            donor = c[0].text_input("Kode donor (semua komponen dari donor ini)")
            bags = c[1].text_area("Atau nomor kantong (satu per baris)", height=80)
            sure = st.checkbox("Saya memahami dampak recall dan datanya sudah diverifikasi")
            if st.form_submit_button("Terbitkan recall", type="primary"):
                if not sure:
                    st.error("Centang konfirmasi terlebih dahulu.")
                else:
                    ok, result = U.act(lambda: S.issue_recall(me, reason=reason, donor_code=donor, bag_numbers=S.parse_lines(bags)),
                                       lambda r: f"Recall {r['id']} diterbitkan — {len(r['affected'])} unit terdampak di RS")
                    if ok:
                        st.rerun()
    with tabs[2]:
        _recall_list(S.fetch_all("SELECT * FROM recalls WHERE supplier = ? ORDER BY issued_at DESC", (supplier,)))


# ==========================================================================
# QR & SCAN
# ==========================================================================
def page_scan() -> None:
    me = _me()
    U.page_title("QR & scan", "Pindai kantong untuk melihat status & jejak, atau cetak ulang label QR", "Pelacakan")
    tabs = st.tabs(["Pindai kantong", "Cetak label QR"])
    with tabs[0]:
        cols = st.columns([2, 3])
        with cols[0]:
            with U.panel("scan_in", "Pindai"):
                scanned = U.scan_widget("scan_main")
        with cols[1]:
            with U.panel("scan_out", "Hasil"):
                if not scanned:
                    st.caption("Belum ada kantong yang dipindai.")
                else:
                    unit = S.find_unit(scanned)
                    if unit is None:
                        st.error(f"Kantong {scanned} tidak ditemukan.")
                    else:
                        if st.session_state.get("last_scan_logged") != unit["unit_id"]:
                            S.record_scan(me, unit["unit_id"])
                            st.session_state["last_scan_logged"] = unit["unit_id"]
                        _unit_panel(me, S.find_unit(unit["unit_id"]))
    with tabs[1]:
        c = st.columns(3)
        status = c[0].selectbox("Status", ["Karantina & Tersedia", *S.UNIT_STATUSES], key="lbl_status")
        days = c[1].number_input("Diterima dalam (hari terakhir)", 1, 365, 3)
        statuses = (S.KARANTINA, S.TERSEDIA) if status == "Karantina & Tersedia" else (status,)
        units = S.fetch_all(f"SELECT * FROM blood_units WHERE status IN ({','.join('?' * len(statuses))}) AND received_at >= ? "
                            "ORDER BY received_at DESC", (*statuses, str(S.today() - timedelta(days=int(days) - 1))))
        chosen = c[2].multiselect("Pilih kantong (kosong = semua)", [unit["unit_id"] for unit in units])
        if chosen:
            units = [unit for unit in units if unit["unit_id"] in chosen]
        st.caption(f"{len(units)} label")
        if units:
            st.download_button("Unduh lembar label (HTML, siap cetak)", U.label_sheet_html(units), "label_qr_kantong.html",
                               "text/html", icon=":material/print:")
            U.qr_grid(units[:60])


# ==========================================================================
# BLOOD TRACKING
# ==========================================================================
def page_tracking() -> None:
    U.page_title("Blood tracking", "Jejak lengkap kantong (siapa, kapan, status apa) serta telusur donor ↔ pasien", "Pelacakan")
    tabs = st.tabs(["Jejak kantong", "Telusur donor", "Telusur pasien"])
    with tabs[0]:
        default = st.session_state.pop("track_query", "")
        if default:
            st.session_state["track_input"] = default
        query = st.text_input("ID unit atau nomor kantong", key="track_input", placeholder="mis. BD-261205-0057 atau K715140")
        if not query:
            st.caption("Ketik ID unit / no. kantong, atau gunakan menu QR & scan.")
        else:
            unit = S.find_unit(query)
            if unit is None:
                st.error("Kantong tidak ditemukan.")
            else:
                _tracking_detail(unit)
    with tabs[1]:
        donor = st.text_input("Kode donor", placeholder="mis. DN-RECALL-01")
        if donor:
            U.table(S.trace_donor(donor), {"unit_id": "Unit", "bag_number": "No. kantong", "golongan": "Gol.",
                                           "component": "Komp.", "status": "Status", "service_unit": "Unit layanan",
                                           "pasien": "Pasien penerima", "mrn": "No. RM", "issued_at": "Dikeluarkan"},
                    key="tr_donor", empty="Tidak ada kantong dari donor ini.")
    with tabs[2]:
        mrn = st.text_input("No. rekam medis pasien")
        if mrn:
            U.table(S.trace_patient(mrn), {"permintaan": "Permintaan", "unit_id": "Unit", "bag_number": "No. kantong",
                                           "golongan": "Gol.", "component": "Komp.", "donor_code": "Donor", "supplier": "UTD",
                                           "status": "Status", "issued_at": "Dikeluarkan"},
                    key="tr_patient", empty="Pasien belum pernah menerima kantong.")


def _tracking_detail(unit: dict) -> None:
    events = S.unit_events(unit["unit_id"])
    left, right = st.columns([2, 3])
    with left:
        with U.panel("tr_unit"):
            U.unit_card(unit)
            stages = S.unit_stages(unit)
            current = next((index for index, (_, done) in enumerate(stages) if not done), len(stages))
            U.stepper([(label, "done" if done else ("cur" if index == current else "todo"))
                       for index, (label, done) in enumerate(stages)])
            md(U.qr_label_html(unit))
            U.unit_details(unit)
        ds = S.fetch_all("""SELECT d.*, p.name AS patient_name, p.mrn FROM distributions d JOIN blood_requests r ON r.id = d.request_id
                            JOIN patients p ON p.id = r.patient_id WHERE d.unit_id = ? ORDER BY d.issued_at""", (unit["unit_id"],))
        if ds:
            with U.panel("tr_ds", "Penerima"):
                md("".join(_li(f'{esc(row["patient_name"])} · RM {esc(row["mrn"])}',
                               f'{esc(row["request_id"])} · {esc(row["service_unit"])} · {U.fmt_time(row["issued_at"])}',
                               chip(row["outcome"])) for row in ds))
    with right:
        with U.panel("tr_tl", f"Timeline ({len(events)} kejadian)", "Terbaru di atas · log tidak dapat diubah (append-only)"):
            U.timeline(events)
            frame = [{"Waktu": row["at"], "Aktivitas": row["action"], "Dari": row["from_status"] or "",
                      "Ke": row["to_status"] or "", "Petugas": row["actor"], "Role": row["role"], "Keterangan": row["notes"] or ""}
                     for row in events]
            st.download_button("Ekspor timeline (CSV)", S.to_csv(frame), f"jejak_{unit['unit_id']}.csv", "text/csv",
                               icon=":material/download:")


# ==========================================================================
# LAPORAN
# ==========================================================================
def page_laporan() -> None:
    me = _me()
    U.page_title("Laporan & ekspor", "Stok, penerimaan, pengeluaran, permintaan, pemusnahan, pasokan UTD, hemovigilans, tracking",
                 "Manajemen")
    c = st.columns([3, 1.2, 1.2])
    kind = c[0].selectbox("Jenis laporan", S.REPORT_TYPES)
    start = c[1].date_input("Dari", S.today() - timedelta(days=30), format="DD/MM/YYYY")
    end = c[2].date_input("Sampai", S.today(), format="DD/MM/YYYY")
    try:
        rows = S.build_report(kind, start, end)
        summary = S.report_summary(start, end)
    except S.WorkflowError as exc:
        st.error(str(exc))
        return
    U.kpi_row([("Darah masuk", summary["masuk"], "kantong pada periode", "blue"),
               ("Darah keluar", summary["keluar"], "kantong pada periode", "violet"),
               ("Permintaan", summary["permintaan"], "pada periode", "amber"),
               ("Dimusnahkan", summary["dimusnahkan"], "disetujui pada periode", "gray")])
    st.write("")
    with U.panel("rpt", kind, "Laporan stok selalu menampilkan posisi saat ini" if kind == S.REPORT_TYPES[0]
                 else f"{fmt_date(start)} – {fmt_date(end)} · {len(rows)} baris"):
        U.table(rows, {key: key for key in (rows[0] if rows else {})}, key="rpt_tbl", height=480,
                empty="Tidak ada data pada periode ini.")
        filename = f"{kind.split('(')[0].strip().lower().replace(' ', '_').replace('&', 'dan')}_{start}_{end}.csv"
        st.download_button("Ekspor CSV (Excel)", S.to_csv(rows), filename, "text/csv", icon=":material/download:",
                           disabled=not rows, on_click=lambda: S.log_access(me, f"ekspor {kind}"))


# ==========================================================================
# PENGGUNA & HAK AKSES
# ==========================================================================
def page_pengguna() -> None:
    me = _me()
    U.page_title("Pengguna & hak akses", "Admin SIMRS mengelola akun, peran, unit kerja, dan reset kata sandi", "Manajemen")
    U.banner("Admin tidak melakukan transaksi darah. Admin dapat <b>melihat</b> dashboard, inventori, laporan, dan audit "
             "untuk memantau sistem, serta <b>mengelola akun & hak akses</b>.", "blue")
    resets = S.notifications_for(me, kind="Pengguna", limit=20)
    pending_resets = [row for row in resets if not row["read_at"]]
    if pending_resets:
        with U.panel("resets", f"Permintaan reset kata sandi ({len(pending_resets)})"):
            for row in pending_resets:
                cols = st.columns([5, 1.2], vertical_alignment="center")
                cols[0].markdown(_li(esc(row["body"]), U.fmt_time(row["created_at"])), unsafe_allow_html=True)
                if cols[1].button("Selesai", key=f"rs_{row['id']}", width="stretch"):
                    S.mark_read(me, [row["id"]])
                    st.rerun()
    tabs = st.tabs(["Daftar pengguna", "Matriks hak akses"])
    with tabs[0]:
        if st.button("Tambah pengguna", icon=":material/person_add:", type="primary"):
            _add_user_dialog()
        users = S.fetch_all("SELECT * FROM users ORDER BY role, username")
        for row in users:
            row["aktif"] = "Aktif" if row["is_active"] else "Nonaktif"
            locked = S.parse_ts(row["locked_until"])
            row["kunci"] = f"Terkunci s/d {locked:%H.%M}" if locked and locked > S.now() else ""
        selected = U.table(users, {"username": "Username", "full_name": "Nama", "role": "Role", "service_unit": "Unit / UTD",
                                   "aktif": "Status", "kunci": "Kunci", "last_login_at": "Login terakhir"},
                           key="usr_tbl", select=True, formatters={"last_login_at": U.fmt_time})
        if selected:
            _edit_user(me, selected)
    with tabs[1]:
        matrix = [{"Hak akses": label, **{role: "✓" if role in S.PERMISSIONS.get(key, set()) else "" for role in S.ROLES}}
                  for key, label in S.PERMISSION_LABELS.items()]
        st.dataframe(pd.DataFrame(matrix), hide_index=True, height=620)
        st.caption("Hak akses melekat pada peran dan diterapkan di backend (setiap aksi diperiksa ulang di server). "
                   "Dokter, perawat, dan unit layanan hanya melihat data unitnya sendiri; akun UTD hanya data UTD-nya.")


def _unit_choices(role: str) -> list[str] | None:
    if role in S.WARD_ROLES:
        return S.SERVICE_UNITS
    if role == S.ROLE_PMI:
        return S.SUPPLIERS
    return None


@st.dialog("Tambah pengguna", width="medium")
def _add_user_dialog() -> None:
    me = _me()
    username = st.text_input("Username *", help="3–20 karakter: huruf kecil, angka, titik")
    full_name = st.text_input("Nama lengkap *")
    role = st.selectbox("Role", S.ROLES, index=S.ROLES.index(S.ROLE_PETUGAS))
    choices = _unit_choices(role)
    unit = st.selectbox("Unit kerja / UTD", choices) if choices else None
    password = st.text_input("Kata sandi sementara *", type="password", help="Min. 8 karakter, huruf + angka")
    st.caption("Pengguna wajib mengganti kata sandi saat login pertama.")
    if st.button("Simpan", type="primary"):
        if U.act(lambda: S.create_user(me, username=username, full_name=full_name, role=role, service_unit=unit,
                                       temporary_password=password), f"Pengguna {username} ditambahkan")[0]:
            st.rerun()


def _edit_user(me: dict, row: dict) -> None:
    cols = st.columns(2)
    with cols[0]:
        with U.panel("usr_edit", f"Ubah {row['username']}"):
            full_name = st.text_input("Nama lengkap", row["full_name"], key=f"ufn_{row['id']}")
            role = st.selectbox("Role", S.ROLES, index=S.ROLES.index(row["role"]), key=f"url_{row['id']}")
            choices = _unit_choices(role)
            unit = None
            if choices:
                unit = st.selectbox("Unit kerja / UTD", choices,
                                    index=choices.index(row["service_unit"]) if row["service_unit"] in choices else 0,
                                    key=f"uun_{row['id']}_{role}")
            active = st.toggle("Akun aktif", bool(row["is_active"]), key=f"uac_{row['id']}")
            if st.button("Simpan perubahan", type="primary", key=f"usv_{row['id']}"):
                if U.act(lambda: S.update_user(me, row["id"], full_name=full_name, role=role, service_unit=unit,
                                               is_active=active), "Data pengguna diperbarui")[0]:
                    st.rerun()
    with cols[1]:
        with U.panel("usr_reset", "Reset kata sandi", "Juga membuka kunci akun yang terkunci"):
            password = st.text_input("Kata sandi sementara", type="password", key=f"upw_{row['id']}")
            if st.button("Reset kata sandi", key=f"urs_{row['id']}"):
                if U.act(lambda: S.reset_user_password(me, row["id"], password),
                         f"Kata sandi {row['username']} direset — wajib diganti saat login")[0]:
                    st.rerun()


# ==========================================================================
# AUDIT, PENGATURAN, PROFIL
# ==========================================================================
def page_audit() -> None:
    me = _me()
    U.page_title("Audit log", "Semua aksi pengguna tercatat dan tidak dapat diubah", "Manajemen")
    c = st.columns([1.2, 2, 1.2, 1.2])
    role = c[0].selectbox("Role", ["Semua", *S.ROLES, "Sistem"])
    text = c[1].text_input("Cari (aksi / pengguna / ID)")
    start = c[2].date_input("Dari", S.today() - timedelta(days=7), format="DD/MM/YYYY")
    end = c[3].date_input("Sampai", S.today(), format="DD/MM/YYYY")
    clauses, params = ["at BETWEEN ? AND ?"], [f"{start} 00:00:00", f"{end} 23:59:59"]
    if role != "Semua":
        clauses.append("role = ?")
        params.append(role)
    if text.strip():
        clauses.append("(action LIKE ? OR actor LIKE ? OR entity_id LIKE ? OR details LIKE ?)")
        params.extend([f"%{text.strip()}%"] * 4)
    rows = S.fetch_all("SELECT at, actor, username, role, action, entity, entity_id, details FROM audit_log WHERE "
                       + " AND ".join(clauses) + " ORDER BY id DESC LIMIT 2000", params)
    st.caption(f"{len(rows)} entri")
    U.table(rows, {"at": "Waktu", "actor": "Pengguna", "role": "Role", "action": "Aksi", "entity": "Objek",
                   "entity_id": "ID", "details": "Detail"}, key="audit_tbl", height=560)
    st.download_button("Ekspor CSV", S.to_csv(rows), f"audit_{start}_{end}.csv", "text/csv", icon=":material/download:",
                       disabled=not rows, on_click=lambda: S.log_access(me, "ekspor audit log"))


def page_pengaturan() -> None:
    me = _me()
    U.page_title("Pengaturan ambang & notifikasi", "Ambang peringatan otomatis yang dipakai dashboard dan notifikasi", "Manajemen")
    settings = S.get_settings()
    cols = st.columns([2, 3])
    with cols[0]:
        with U.panel("set_form", "Ambang peringatan"):
            with st.form("settings"):
                values = {key: st.number_input(S.SETTINGS_LABELS[key], *S.SETTINGS_RANGE[key], settings[key])
                          for key in S.SETTINGS_DEFAULT}
                if st.form_submit_button("Simpan", type="primary", disabled=not S.can(me, "settings.manage")):
                    if U.act(lambda: S.update_settings(me, {k: int(v) for k, v in values.items()}), "Pengaturan disimpan")[0]:
                        st.rerun()
    with cols[1]:
        with U.panel("set_rules", "Aturan notifikasi otomatis"):
            st.dataframe(pd.DataFrame(S.NOTIFICATION_RULES, columns=["Notifikasi", "Pemicu", "Penerima", "Mekanisme"]),
                         hide_index=True)


def page_profil() -> None:
    me = _me()
    U.page_title("Profil saya", "", "Akun")
    cols = st.columns(2)
    with cols[0]:
        with U.panel("prof", "Informasi akun"):
            U.kv([("Nama", esc(me["full_name"])), ("Username", esc(me["username"])), ("Role", esc(me["role"])),
                  ("Unit / UTD", esc(me["service_unit"] or "-"))])
            st.write("")
            st.caption("Hak akses Anda:")
            md(" ".join(chip(label, "gray") for key, label in S.PERMISSION_LABELS.items() if S.can(me, key)) or "-")
    with cols[1]:
        with U.panel("pwd", "Ganti kata sandi"):
            change_password_form(me)


def change_password_form(me: dict) -> None:
    with st.form("pwd_form", clear_on_submit=True):
        current = st.text_input("Kata sandi saat ini", type="password")
        new = st.text_input("Kata sandi baru", type="password", help="Min. 8 karakter, berisi huruf dan angka")
        confirm = st.text_input("Ulangi kata sandi baru", type="password")
        if st.form_submit_button("Simpan kata sandi", type="primary"):
            if U.act(lambda: S.change_password(me, current, new, confirm), "Kata sandi diperbarui")[0]:
                st.session_state["user"] = {**me, "must_change_password": 0}
                st.rerun()
