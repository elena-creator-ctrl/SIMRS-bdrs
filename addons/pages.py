"""Halaman tambahan (add-on). Didaftarkan ke menu lewat `add_to_sections()`.

Semua halaman hanya MEMBACA data aplikasi asli, kecuali checklist harian yang
menulis ke tabel `addon_checklist_*` miliknya sendiri.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Callable

import pandas as pd
import streamlit as st

import bdrs_store as S
import bdrs_ui as U
from addons import checklist as C
from addons import data as D
from addons import illustrations as I

BDRS = {S.ROLE_PETUGAS, S.ROLE_KEPALA}
ALL = set(S.ROLES)

STATUS_COLOR = {
    S.KARANTINA: "#D9911A", S.TERSEDIA: "#1F8A4C", S.CROSSMATCH: "#2F6FE0", S.SIAP: "#6D3FD1",
    S.DIKEMBALIKAN: "#E06A10",
}
DAYS_ID = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]


def _go_tracking(unit_id: str) -> None:
    st.session_state["track_query"] = unit_id
    U.go("tracking")


def _card(title: str, value: Any, sub: str = "") -> str:
    return (f"<div class='ax-card'><div class='ax-card-t'>{U.esc(title)}</div><div class='ax-card-v'>{U.esc(value)}</div>"
            f"<div class='ax-card-s'>{U.esc(sub)}</div></div>")


def _cards(items: list[tuple[str, Any, str]]) -> None:
    for column, item in zip(st.columns(len(items)), items):
        with column:
            U.md(_card(*item))


# ==========================================================================
# B1 Peta penyimpanan
# ==========================================================================
def page_peta() -> None:
    U.page_title("Peta penyimpanan", "Di mana setiap kantong berada, per alat dan rak", "Add-on · Operasional")
    units = D.storage_units()
    f1, f2, f3 = st.columns(3)
    groups = f1.multiselect("Golongan", S.BLOOD_GROUPS, placeholder="Semua golongan", key="ax_peta_grp")
    comps = f2.multiselect("Komponen", list(S.COMPONENTS), placeholder="Semua komponen", key="ax_peta_comp")
    statuses = f3.multiselect("Status", list(STATUS_COLOR), placeholder="Semua status", key="ax_peta_st")
    shown = [u for u in units
             if (not groups or f"{u['abo']}{u['rhesus']}" in groups)
             and (not comps or u["component"] in comps)
             and (not statuses or u["status"] in statuses)]

    legend = "".join(f"<span><i style='background:{c}'></i>{U.esc(s)}</span>" for s, c in STATUS_COLOR.items())
    legend += ("<span><i style='background:#fff;outline:2px dashed #0E0F12'></i>Kedaluwarsa</span>"
               "<span><i style='background:repeating-linear-gradient(45deg,#C8102E 0 3px,#0E0F12 3px 5px)'></i>Recall</span>")
    U.md(f"<div class='ax-legend'>{legend}</div>")

    by_loc: dict[str, list[dict]] = defaultdict(list)
    for unit in shown:
        by_loc[unit["location"]].append(unit)
    locations = list(S.LOCATIONS) + [loc for loc in by_loc if loc not in S.LOCATIONS]
    blocks = []
    for loc in locations:
        bags = []
        for u in by_loc.get(loc, []):
            group = f"{u['abo']}{u['rhesus']}"
            css = "ax-bag" + (" exp" if S.is_expired(u) else "") + (" rc" if u["recall_flag"] else "")
            tip = f"{u['unit_id']} · {group} {u['component']} · {u['status']} · kedaluwarsa {U.fmt_date(u['expiry_date'])}"
            bags.append(f"<div class='{css}' style='--c:{STATUS_COLOR.get(u['status'], '#9AA0A8')}' "
                        f"title='{U.esc(tip)}'>{U.esc(group)}<small>{U.esc(u['component'])}</small></div>")
        kind = "karantina" if loc == S.QUARANTINE_LOCATION else ("2–6 °C" if "refrigerator" in loc else
                                                                 ("20–24 °C, digoyang" if "agitator" in loc.lower() else "beku"))
        inner = "".join(bags) or "<div class='ax-none'>Kosong</div>"
        blocks.append(f"<div class='ax-loc'><div class='ax-loc-head'><div><div class='ax-loc-name'>{U.esc(loc)}</div>"
                      f"<div class='ax-loc-kind'>{U.esc(kind)}</div></div><div class='ax-loc-n'>{len(by_loc.get(loc, []))}</div>"
                      f"</div><div class='ax-shelf'>{inner}</div></div>")
    U.md(f"<div class='ax-map'>{''.join(blocks)}</div>")
    st.caption(f"{len(shown)} dari {len(units)} kantong di penyimpanan ditampilkan. Arahkan kursor ke kantong untuk detail. "
               "Keterangan suhu tiap alat hanya penanda tampilan, acuan resmi tetap SOP.")

    if shown:
        with U.panel("ax_peta_detail", "Detail kantong"):
            choice = st.selectbox("Pilih kantong", [u["unit_id"] for u in shown], key="ax_peta_pick",
                                  format_func=lambda uid: next(f"{u['unit_id']} · {u['abo']}{u['rhesus']} {u['component']} · "
                                                               f"{u['location']}" for u in shown if u["unit_id"] == uid))
            unit = S.find_unit(choice)
            if unit:
                U.unit_card(unit)
                if U.has_page("tracking") and st.button("Buka di Blood tracking", icon=":material/timeline:",
                                                        key="ax_peta_track"):
                    _go_tracking(unit["unit_id"])
    else:
        U.md(I.empty("Tidak ada kantong yang cocok dengan filter", "Kosongkan filter untuk melihat semua kantong."))


# ==========================================================================
# B2 Kalender kedaluwarsa
# ==========================================================================
def page_kalender() -> None:
    U.page_title("Kalender kedaluwarsa", "Kapan kantong di penyimpanan akan kedaluwarsa, 30 hari ke depan",
                 "Add-on · Operasional")
    today = S.today()
    warn_days = S.get_settings()["near_expiry_days"]
    rows = D.expiry_window(30)
    overdue = [r for r in rows if r["expiry_date"] < str(today)]
    upcoming = [r for r in rows if r["expiry_date"] >= str(today)]
    per_day = Counter(r["expiry_date"][:10] for r in upcoming)

    _cards([("30 hari ke depan", len(upcoming), "kantong akan kedaluwarsa"),
            (f"≤ {warn_days} hari", sum(n for d, n in per_day.items() if d <= str(today + timedelta(days=warn_days))),
             "masuk batas peringatan"),
            ("Hari terpadat", max(per_day.values()) if per_day else 0,
             U.fmt_date(max(per_day, key=per_day.get)) if per_day else "–"),
            ("Sudah lewat", len(overdue), "masih di penyimpanan")])
    if overdue:
        U.banner(f"<b>{len(overdue)} kantong sudah kedaluwarsa</b> tetapi masih di penyimpanan. "
                 "Ajukan lewat menu Pengembalian & pemusnahan.", "red")

    cells = [f"<div class='ax-dow'>{d}</div>" for d in DAYS_ID]
    cells += ["<div class='ax-day blank'></div>"] * today.weekday()
    for offset in range(30):
        day = today + timedelta(days=offset)
        n = per_day.get(str(day), 0)
        level = 0 if n == 0 else 1 if n == 1 else 2 if n <= 3 else 3 if n <= 5 else 4
        css = f"ax-day l{level}" + (" today" if offset == 0 else "") + (" warn" if offset <= warn_days else "")
        label = f"{day.day} {U.MONTHS[day.month - 1]}"
        cells.append(f"<div class='{css}' title='{n} kantong · {label}'><div class='ax-day-d'>{label}</div>"
                     f"<div class='ax-day-n'>{n or ''}</div></div>")
    U.md(f"<div class='ax-cal'>{''.join(cells)}</div>")
    U.md("<div class='ax-legend' style='margin-top:.6rem'><span><i style='background:#FDEBEE'></i>1</span>"
         "<span><i style='background:#F8B9C4'></i>2–3</span><span><i style='background:#E5546D'></i>4–5</span>"
         "<span><i style='background:#A00D27'></i>≥ 6 kantong</span>"
         f"<span><i style='background:#D9911A'></i>batas peringatan ({warn_days} hari, dari Pengaturan ambang)</span></div>")

    if upcoming:
        with U.panel("ax_kal_day", "Daftar kantong per tanggal"):
            days = sorted(per_day)
            pick = st.selectbox("Tanggal", days, key="ax_kal_pick",
                                format_func=lambda d: f"{U.fmt_date(d)} · {per_day[d]} kantong")
            U.table([r for r in upcoming if r["expiry_date"][:10] == pick],
                    {"unit_id": "ID unit", "bag_number": "No. kantong", "abo": "ABO", "rhesus": "Rh",
                     "component": "Komponen", "location": "Lokasi", "status": "Status"}, key="ax_kal_table")
    else:
        U.md(I.empty("Tidak ada kantong yang kedaluwarsa dalam 30 hari", "Stok aman dari sisi umur simpan."))


# ==========================================================================
# B3 Analitik & tren
# ==========================================================================
def _week(value: str) -> str:
    day = date.fromisoformat(value[:10])
    start = day - timedelta(days=day.weekday())
    return f"{start.isoformat()}"


def page_analitik() -> None:
    U.page_title("Analitik & tren", "Pemakaian, pemenuhan permintaan, waktu layanan, dan pemusnahan", "Add-on · Manajemen")
    period = st.radio("Periode", [30, 90], format_func=lambda d: f"{d} hari terakhir", horizontal=True, key="ax_an_period")
    start = S.today() - timedelta(days=period - 1)
    issued = D.issued_since(start)
    reqs = D.requests_since(start)
    tat = D.turnaround_since(start)
    disposed = D.disposals_since(start)

    closed = [r for r in reqs if r["status"] in S.REQ_CLOSED]
    done = [r for r in closed if r["status"] == S.REQ_SELESAI]
    fill_pct = f"{round(len(done) * 100 / len(closed))}%" if closed else "–"
    avg_tat = f"{sum(r['hours'] for r in tat) / len(tat):.1f} jam" if tat else "–"
    waste_pct = (f"{round(len(disposed) * 100 / (len(disposed) + len(issued)))}%"
                 if (disposed or issued) else "–")
    _cards([("Kantong keluar", len(issued), f"sejak {U.fmt_date(start)}"),
            ("Permintaan", len(reqs), f"{sum(1 for r in reqs if r['priority'] == 'CITO')} CITO"),
            ("Terpenuhi", fill_pct, "dari permintaan yang sudah ditutup"),
            ("Waktu layanan", avg_tat, "rata-rata permintaan → kantong keluar"),
            ("Pemusnahan", waste_pct, f"{len(disposed)} kantong dimusnahkan")])
    st.write("")

    left, right = st.columns(2)
    with left:
        with U.panel("ax_an_week", "Pemakaian per minggu", "Kantong keluar per komponen, minggu dimulai Senin"):
            if issued:
                frame = pd.DataFrame(issued)
                frame["Minggu"] = frame["issued_at"].map(_week)
                pivot = frame.pivot_table(index="Minggu", columns="component", values="grp", aggfunc="count", fill_value=0)
                pivot.index = [f"{i + 1:02d} · {int(d[8:10])} {U.MONTHS[int(d[5:7]) - 1]}" for i, d in enumerate(pivot.index)]
                palette = ["#C8102E", "#2A2D34", "#D9911A", "#2F6FE0", "#6D3FD1"][:len(pivot.columns)]
                st.bar_chart(pivot, height=260, color=palette, x_label="Minggu mulai", y_label="Kantong")
            else:
                U.md(I.empty("Belum ada kantong keluar pada periode ini"))
    with right:
        with U.panel("ax_an_grp", "Pemakaian per golongan darah"):
            if issued:
                counts = Counter(r["grp"] for r in issued)
                frame = pd.DataFrame({"Golongan": S.BLOOD_GROUPS, "Kantong": [counts.get(g, 0) for g in S.BLOOD_GROUPS]})
                st.bar_chart(frame, x="Golongan", y="Kantong", color=U.BRAND, height=260)
            else:
                U.md(I.empty("Belum ada data"))

    left, right = st.columns(2)
    with left:
        with U.panel("ax_an_unit", "Unit layanan paling sering meminta"):
            if reqs:
                counts = Counter(r["service_unit"] for r in reqs)
                frame = pd.DataFrame(counts.most_common(), columns=["Unit", "Permintaan"])
                st.bar_chart(frame, x="Unit", y="Permintaan", color="#2A2D34", horizontal=True, height=240)
            else:
                U.md(I.empty("Belum ada permintaan"))
    with right:
        with U.panel("ax_an_status", "Status permintaan & waktu layanan"):
            status_counts = Counter(r["status"] for r in reqs)
            U.md(" ".join(f"{U.chip(s)} <b>{n}</b>" for s, n in status_counts.most_common()) or "–")
            by_prio: dict[str, list[float]] = defaultdict(list)
            for row in tat:
                by_prio[row["priority"]].append(row["hours"])
            st.write("")
            U.kv([(f"Rata-rata {p}", f"{sum(v) / len(v):.1f} jam · {len(v)} permintaan") for p, v in sorted(by_prio.items())]
                 or [("Waktu layanan", "belum ada data")])
            st.caption("Waktu layanan = permintaan dibuat sampai kantong pertama dikeluarkan.")

    with U.panel("ax_an_waste", "Pemusnahan per komponen", "Hanya pemusnahan yang sudah disetujui"):
        if disposed:
            used = Counter(r["component"] for r in issued)
            gone = Counter(r["component"] for r in disposed)
            reasons: dict[str, Counter] = defaultdict(Counter)
            for row in disposed:
                reasons[row["component"]][row["reason"]] += 1
            rows = [{"Komponen": c, "Dimusnahkan": gone[c], "Keluar": used.get(c, 0),
                     "Tingkat": f"{round(gone[c] * 100 / (gone[c] + used.get(c, 0)))}%",
                     "Alasan terbanyak": reasons[c].most_common(1)[0][0]} for c in gone]
            U.table(rows, {k: k for k in ["Komponen", "Dimusnahkan", "Keluar", "Tingkat", "Alasan terbanyak"]},
                    key="ax_an_waste_t")
        else:
            U.md(I.empty("Tidak ada pemusnahan pada periode ini"))
    st.caption("Angka dihitung langsung dari tabel transaksi dan bisa dicocokkan dengan menu Laporan & ekspor.")


# ==========================================================================
# B5 Ringkasan shift
# ==========================================================================
def _shift_text(work_date: date, shift: str, since: datetime, data: dict[str, Any], check: tuple[int, int] | None) -> str:
    threshold = data["settings"]["low_stock_threshold"]
    low = [g for g in S.BLOOD_GROUPS if data["stock"].get(g, 0) <= threshold]
    p, k = data["pending"], data["kpi"]
    low_text = ", ".join("%s (%d)" % (g, data["stock"].get(g, 0)) for g in low) or "tidak ada"
    lines = [
        f"RINGKASAN SHIFT {shift.upper()} – {U.fmt_date(work_date)}",
        f"Sejak {U.fmt_dt(S.ts(since))} s/d {U.fmt_dt(S.ts())}",
        "",
        "AKTIVITAS",
        f"- Kantong diterima: {data['received']}",
        f"- Pemeriksaan selesai: {data['examined']} (tidak layak: {data['rejected_exam']})",
        f"- Kantong dikeluarkan: {data['issued']} (dikembalikan: {data['returned']})",
        f"- Permintaan baru: {data['new_requests']} (CITO: {data['new_cito']})",
        "",
        "PEKERJAAN TERTUNDA",
        f"- Menunggu pemeriksaan: {p.get('pemeriksaan', 0)}",
        f"- Permintaan menunggu verifikasi: {p.get('permintaan', 0)}",
        f"- Sampel perlu diterima: {p.get('sampel', 0)}",
        f"- Siap crossmatch: {p.get('crossmatch', 0)}",
        f"- Siap keluar: {p.get('distribusi', 0)}",
        f"- Pemusnahan menunggu persetujuan: {p.get('pemusnahan', 0)}",
        "",
        "PERINGATAN",
        f"- Stok tersedia total: {k['stok_tersedia']} kantong",
        f"- Stok menipis/habis (≤ {threshold}): {low_text}",
        f"- Mendekati kedaluwarsa: {k['mendekati_kedaluwarsa']} · sudah kedaluwarsa: {k['kedaluwarsa_aktif']}",
    ]
    if data["suhu_out"] is not None:
        lines.append(f"- Catatan suhu di luar batas: {data['suhu_out']}")
    if check:
        lines.append(f"- Checklist shift: {check[0]}/{check[1]} tugas selesai")
    lines += ["", "(Data dummy · SIMRS BDRS)"]
    return "\n".join(lines)


def page_ringkasan() -> None:
    U.page_title("Ringkasan shift", "Rekap otomatis untuk serah terima antarpetugas", "Add-on · Operasional")
    work_date_now, shift_now = C.current_shift()
    a, b = st.columns(2)
    work_date = a.date_input("Tanggal kerja", value=work_date_now, max_value=S.today(), key="ax_rs_date", format="DD/MM/YYYY")
    shift = b.selectbox("Shift", [name for name, _ in C.SHIFTS], index=[n for n, _ in C.SHIFTS].index(shift_now),
                        key="ax_rs_shift")
    since = C.shift_start(work_date, shift)
    if since > S.now():
        U.md(I.empty("Shift ini belum dimulai", "Pilih shift yang sedang berjalan atau sudah lewat."))
        return
    data = D.shift_summary(since)
    C.init_tables()
    total = len(C.items())
    check = (len(C.done_map(work_date, shift)), total) if total else None

    _cards([("Diterima", data["received"], "kantong"), ("Diperiksa", data["examined"], f"{data['rejected_exam']} tidak layak"),
            ("Dikeluarkan", data["issued"], f"{data['returned']} dikembalikan"),
            ("Permintaan baru", data["new_requests"], f"{data['new_cito']} CITO")])
    st.write("")
    text = _shift_text(work_date, shift, since, data, check)
    left, right = st.columns([3, 2])
    with left:
        with U.panel("ax_rs_text", "Teks serah terima", "Klik ikon salin di pojok kanan atas kotak, lalu tempel di grup"):
            st.code(text, language=None, wrap_lines=True)
            st.download_button("Unduh .txt", text.encode("utf-8"), file_name=f"ringkasan-shift-{work_date}-{shift.lower()}.txt",
                               mime="text/plain", icon=":material/download:", key="ax_rs_dl")
    with right:
        with U.panel("ax_rs_pending", "Perlu ditindaklanjuti"):
            p = data["pending"]
            items = [("Menunggu pemeriksaan", p.get("pemeriksaan", 0), "pemeriksaan"),
                     ("Permintaan menunggu", p.get("permintaan", 0), "permintaan"),
                     ("Sampel perlu diterima", p.get("sampel", 0), "sampel"),
                     ("Siap crossmatch", p.get("crossmatch", 0), "crossmatch"),
                     ("Siap keluar", p.get("distribusi", 0), "distribusi"),
                     ("Pemusnahan menunggu", p.get("pemusnahan", 0), "pemusnahan")]
            for label, n, key in items:
                tone = "red" if n else "green"
                U.md(f"<div class='li'><span class='li-main'>{U.esc(label)}</span>{U.chip(n, tone)}</div>")
            if check:
                pct = round(check[0] * 100 / check[1])
                U.md(f"<div style='margin-top:.6rem' class='li-sub'>Checklist shift: {check[0]}/{check[1]}</div>"
                     f"<div class='ax-prog'><span style='width:{pct}%'></span></div>")


# ==========================================================================
# B6 Mode monitor
# ==========================================================================
def _monitor_body() -> None:
    threshold = S.get_settings()["low_stock_threshold"]
    stock = S.stock_by_group()
    U.md(f"<div class='ax-mon-head'><div><b>Stok darah tersedia</b><div style='color:#B9BDC4;font-size:.85rem'>"
         f"Diperbarui otomatis tiap 60 detik · data dummy</div></div><div class='ax-mon-clock'>"
         f"{S.now().strftime('%H:%M')}</div></div>")
    tiles = []
    for group in S.BLOOD_GROUPS:
        n = stock.get(group, 0)
        level = S.stock_level(n, threshold)
        css = "ax-tile" + (" out" if level == "Habis" else " low" if level == "Menipis" else "")
        tiles.append(f"<div class='{css}'>{I.blood_badge(group, 58)}<div><div class='ax-tile-n'>{n}</div>"
                     f"<div class='ax-tile-s'>{U.esc(level)}</div></div></div>")
    U.md(f"<div class='ax-mon-grid'>{''.join(tiles)}</div>")
    st.write("")
    left, right = st.columns(2)
    with left:
        with U.panel("ax_mon_req", "Permintaan aktif"):
            reqs = D.active_requests()
            if not reqs:
                U.md(I.empty("Tidak ada permintaan aktif"))
            for r in reqs:
                U.md(f"<div class='li ax-mon-list'><span><span class='li-main'>{U.esc(r['id'])}</span> · "
                     f"{U.esc(r['service_unit'])}<br><span class='li-sub'>{U.esc(r['abo'])}{U.esc(r['rhesus'])} "
                     f"{U.esc(r['component'])} × {r['quantity']}</span></span><span>{U.chip(r['priority'])} "
                     f"{U.chip(r['status'])}</span></div>")
    with right:
        with U.panel("ax_mon_exp", "Kedaluwarsa s/d besok", "Termasuk yang sudah lewat tetapi masih di penyimpanan"):
            rows = D.expiring_soon(1)
            if not rows:
                U.md(I.empty("Tidak ada kantong yang kedaluwarsa hari ini atau besok"))
            for r in rows:
                U.md(f"<div class='li'><span><span class='li-main'>{U.esc(r['unit_id'])}</span><br>"
                     f"<span class='li-sub'>{U.esc(r['abo'])}{U.esc(r['rhesus'])} {U.esc(r['component'])} · "
                     f"{U.esc(r['location'])}</span></span>{U.chip(U.days_text(r['expiry_date']), 'red')}</div>")


def page_monitor() -> None:
    U.page_title("Mode monitor", "Tampilan layar besar untuk TV di ruang bank darah", "Add-on · Pelacakan")
    st.caption("Tips: tekan F11 untuk layar penuh dan ciutkan sidebar. Halaman ini tidak menampilkan data pasien.")

    @st.fragment(run_every=60)
    def live() -> None:
        _monitor_body()

    live()


# ==========================================================================
# C2 Checklist harian
# ==========================================================================
def page_checklist() -> None:
    me = U.user()
    C.init_tables()
    U.page_title("Checklist harian", "Tugas rutin petugas per shift, tercatat nama dan waktunya", "Add-on · Operasional")
    work_date, shift = C.current_shift()
    tasks = C.items()
    done = C.done_map(work_date, shift)
    pct = round(len(done) * 100 / len(tasks)) if tasks else 0
    U.md(f"<div class='li-main'>Shift {U.esc(shift)} · {U.esc(U.fmt_date(work_date))}</div>"
         f"<div class='ax-prog'><span style='width:{pct}%'></span></div>"
         f"<div class='li-sub'>{len(done)}/{len(tasks)} tugas selesai ({pct}%)</div>")
    st.write("")
    with U.panel("ax_ck_list", "Tugas shift ini"):
        if not tasks:
            U.md(I.empty("Belum ada tugas", "Kepala Bank Darah dapat menambahkan tugas di bawah."))
        for task in tasks:
            row = done.get(task["id"])
            cols = st.columns([6, 3], vertical_alignment="center")
            if row:
                cols[0].markdown(f"~~{task['label']}~~")
                cols[1].markdown(f"{U.chip('Selesai', 'green')} <span class='li-sub'>{U.esc(row['done_by'])} · "
                                 f"{U.fmt_time(row['done_at'])}</span>", unsafe_allow_html=True)
            else:
                cols[0].markdown(task["label"])
                if me["role"] in C.CAN_TICK and cols[1].button("Tandai selesai", key=f"ax_ck_{task['id']}",
                                                              icon=":material/check:", width="stretch"):
                    if U.act(lambda: C.tick(me, task["id"]), "Tugas dicentang")[0]:
                        st.rerun()

    if me["role"] in C.CAN_MANAGE:
        with st.expander("Kelola daftar tugas (Kepala Bank Darah)"):
            with st.form("ax_ck_add", clear_on_submit=True):
                label = st.text_input("Tugas baru")
                if st.form_submit_button("Tambah", type="primary"):
                    if U.act(lambda: C.add_item(me, label), "Tugas ditambahkan")[0]:
                        st.rerun()
            for task in C.items(active_only=False):
                on = st.toggle(task["label"], value=bool(task["active"]), key=f"ax_ck_on_{task['id']}")
                if on != bool(task["active"]):
                    if U.act(lambda: C.set_active(me, task["id"], on), "Daftar tugas diperbarui")[0]:
                        st.rerun()
            st.caption("Tugas yang dinonaktifkan tidak dihapus; riwayatnya tetap tersimpan.")

    with U.panel("ax_ck_hist", "Kepatuhan 7 hari terakhir"):
        U.table(C.history(7), {"work_date": "Tanggal", "shift": "Shift", "n": "Selesai", "total": "Jumlah tugas",
                               "pct": "Kepatuhan (%)"}, key="ax_ck_hist_t", formatters={"work_date": U.fmt_date},
                empty="Belum ada catatan checklist.")


# ==========================================================================
# B7 Pusat bantuan & B9 Tentang project
# ==========================================================================
GUIDES = {
    S.ROLE_PETUGAS: [
        ("Menerima darah", "Penerimaan darah → isi data kiriman. Banyak nomor kantong bisa dimasukkan sekaligus; label QR langsung bisa dicetak."),
        ("Memeriksa kantong", "Pemeriksaan → pilih kantong karantina → isi hasil. Hanya hasil Layak dengan semua kriteria terpenuhi yang menjadi stok."),
        ("Melayani permintaan", "Permintaan darah → verifikasi → Sampel pasien → Crossmatch (sistem menyarankan kantong FEFO) → Distribusi dengan scan QR dan checklist."),
        ("Akhir shift", "Isi Checklist harian, lalu buka Ringkasan shift dan salin teksnya ke grup serah terima."),
    ],
    S.ROLE_KEPALA: [
        ("Memantau", "Dashboard dan Analitik & tren untuk stok, pemakaian, waktu layanan, dan pemusnahan."),
        ("Menyetujui", "Pengembalian & pemusnahan → setujui atau tolak usulan pemusnahan."),
        ("Mengatur", "Pengaturan ambang untuk batas stok menipis dan peringatan kedaluwarsa; Checklist harian untuk daftar tugas."),
    ],
    S.ROLE_ADMIN: [
        ("Akun", "Pengguna & hak akses → tambah, ubah role, reset kata sandi, atau nonaktifkan akun."),
        ("Pengawasan", "Audit log mencatat semua tindakan; Laporan & ekspor untuk rekap CSV."),
    ],
    S.ROLE_DOKTER: [
        ("Meminta darah", "Permintaan darah unit → isi pasien, indikasi, komponen, jumlah, prioritas, dan persetujuan."),
        ("Reaksi transfusi", "Hemovigilans → laporkan dan tinjau reaksi."),
        ("Memantau", "Papan permintaan → semua permintaan aktif unit Anda beserta langkah berikutnya."),
    ],
    S.ROLE_PERAWAT: [
        ("Sampel", "Sampel pasien → verifikasi identitas dan label, lalu kirim ke bank darah."),
        ("Transfusi", "Serah terima & transfusi → scan QR, verifikasi dua petugas, catat tanda vital sebelum, 15 menit, dan sesudah."),
        ("Memantau", "Papan permintaan → kotak berwarna menandai permintaan yang perlu sampel atau siap diambil."),
    ],
    S.ROLE_UNIT: [("Permintaan", "Buat dan pantau permintaan darah untuk unit Anda; notifikasi muncul saat statusnya berubah."),
                  ("Memantau", "Papan permintaan → semua permintaan aktif unit Anda dalam satu layar.")],
    S.ROLE_PMI: [
        ("Permintaan stok", "Tanggapi permintaan stok dari rumah sakit."),
        ("Pengiriman", "Manifest pengiriman → daftar kantong yang dikirim."),
        ("Retur & recall", "Putuskan retur dan terbitkan recall bila ada masalah pada donor."),
        ("Kebutuhan stok RS", "Lihat golongan yang menipis di rumah sakit untuk persiapan pengiriman."),
    ],
}
FAQ = [
    ("Kenapa kantong baru belum masuk stok?", "Kantong baru selalu berstatus Karantina. Stok bertambah setelah Pemeriksaan bernilai Layak."),
    ("Kenapa kantong tidak bisa dikeluarkan?", "Kantong karantina, kedaluwarsa, terkena recall, atau belum crossmatch kompatibel otomatis diblokir sistem."),
    ("QR tidak terbaca, bagaimana?", "Ketik ID unit atau nomor kantong di kolom pencarian atau di halaman QR & scan."),
    ("Apa itu FEFO?", "First Expired, First Out: kantong yang paling cepat kedaluwarsa dipakai lebih dulu."),
    ("Data di aplikasi ini asli?", "Tidak. Semua data adalah dummy untuk keperluan prototipe akademik."),
]
GLOSSARY = [
    ("Karantina", "Status awal kantong sebelum diperiksa; belum boleh dipakai."),
    ("Crossmatch", "Uji kecocokan darah donor dengan darah pasien sebelum transfusi."),
    ("FEFO", "First Expired, First Out — prioritas kantong yang lebih dulu kedaluwarsa."),
    ("CITO", "Permintaan darurat yang harus diproses segera."),
    ("Manifest", "Daftar kantong dalam satu pengiriman dari UTD PMI."),
    ("Recall", "Penarikan kantong karena ada masalah pada donor atau komponen."),
    ("Hemovigilans", "Pemantauan dan pelaporan reaksi atau kejadian terkait transfusi."),
    ("UTD", "Unit Transfusi Darah, pemasok kantong darah (mis. PMI)."),
    ("WB / PRC / TC / FFP / Cryo", "Whole Blood, Packed Red Cells, Thrombocyte Concentrate, Fresh Frozen Plasma, Cryoprecipitate."),
]


def page_bantuan() -> None:
    me = U.user()
    U.page_title("Pusat bantuan", "Panduan sesuai peran, pertanyaan umum, dan istilah", "Add-on · Akun")
    U.md(I.greeting(me["full_name"], me["role"], "berikut panduan untuk peran Anda"))
    tab_guide, tab_faq, tab_terms = st.tabs(["Panduan peran", "Pertanyaan umum", "Glosarium"])
    with tab_guide:
        for title, body in GUIDES.get(me["role"], []):
            U.md(f"<div class='ax-help'><b>{U.esc(title)}</b><p>{U.esc(body)}</p></div>")
        if st.button("Tampilkan tur pengenalan lagi", icon=":material/tour:", key="ax_tour_again"):
            st.session_state.pop("ax_tour_seen", None)
            st.rerun()
    with tab_faq:
        for question, answer in FAQ:
            with st.expander(question):
                st.write(answer)
    with tab_terms:
        U.table([{"Istilah": t, "Arti": d} for t, d in GLOSSARY], {"Istilah": "Istilah", "Arti": "Arti"}, key="ax_terms")


# Isi bagian ini bersama tim (nama dan peran bisa diubah langsung di sini).
TEAM = [
    ("Elena", "Merancang dan mengembangkan versi awal aplikasi, struktur basis data, serta flowchart alur kerja bank darah"),
    ("Arya", "Merancang ulang dan mengembangkan aplikasi sesuai blueprint, pengujian alur kerja, serta panduan peran, fitur, dan demo"),
    ("Gabby", "Merancang dan mengembangkan tema warna, logo, serta komponen tampilan antarmuka agar aplikasi rapi dan konsisten"),
    ("Bella", "Merancang dan mengembangkan fitur perkiraan stok, pencatatan suhu penyimpanan, serta pengujian fitur baru"),
    ("Nazwa", "Merancang dan mengembangkan add-on peta penyimpanan, kalender kedaluwarsa, analitik, mode monitor, fitur per role, serta peningkatan pengalaman pengguna"),
]
FLOWCHART_URL = "https://elena-creator-ctrl.github.io/SIMRS-bdrs/flowchart_bdrs.html"


def page_tentang() -> None:
    U.page_title("Tentang project", "SIMRS modul Bank Darah Rumah Sakit & Blood Tracking System", "Add-on · Akun")
    left, right = st.columns([3, 2])
    with left:
        with U.panel("ax_about_bg", "Latar belakang"):
            st.markdown(
                "Berangkat dari observasi magang di unit Bank Darah Rumah Sakit Ortopedi: pencatatan kantong darah "
                "masih banyak dilakukan manual satu per satu, sehingga stok sulit dipantau dan riwayat kantong sulit "
                "ditelusuri.\n\n**Prinsip:** satu kantong = satu identitas = satu riwayat.")
        with U.panel("ax_about_goal", "Tujuan"):
            st.markdown("- Input penerimaan lebih cepat (batch + QR)\n- Stok tersedia akurat secara langsung\n"
                        "- Jejak lengkap setiap kantong (audit trail)\n- Peringatan otomatis kedaluwarsa dan stok\n"
                        "- Aturan keselamatan dikunci sistem")
    with right:
        with U.panel("ax_about_tech", "Teknologi"):
            U.kv([("Bahasa", "Python"), ("Antarmuka", "Streamlit"), ("Database", "SQLite"),
                  ("QR", "segno (buat) · zxing-cpp (baca)"), ("Data", "dummy")])
        st.link_button("Buka flowchart alur kerja", FLOWCHART_URL, icon=":material/account_tree:", width="stretch")
    with U.panel("ax_about_team", "Tim"):
        members = "".join(f"<div class='ax-member'><div class='ax-av'>{U.esc(n[0])}</div><div><b>{U.esc(n)}</b><br>"
                          f"<small>{U.esc(r)}</small></div></div>" for n, r in TEAM)
        U.md(f"<div class='ax-team'>{members}</div>")
    st.caption("Prototipe akademik. Bukan sistem klinis dan tidak boleh dipakai untuk keputusan pelayanan nyata.")


# ==========================================================================
# B10 Papan permintaan (Dokter, Perawat, Unit Layanan)
# ==========================================================================
STAGES = [
    ("verif", "Menunggu verifikasi", "#8A8F98"),
    ("sampel", "Perlu sampel", "#D9911A"),
    ("proses", "Diproses bank darah", "#2F6FE0"),
    ("siap", "Siap diambil", "#6D3FD1"),
    ("keluar", "Dikeluarkan", "#1F8A4C"),
]


def _stage(req: dict) -> tuple[str, str, bool]:
    """(tahap, langkah berikutnya, perlu tindakan ruangan?)"""
    prog, sample = req["progress"], req["sample_status"]
    if req["status"] == S.REQ_MENUNGGU:
        return "verif", "Tunggu verifikasi dari bank darah.", False
    if prog["issued"] >= req["quantity"] or (prog["issued"] and req["status"] != S.REQ_SIAP):
        return "keluar", "Verifikasi dua petugas di sisi pasien, mulai transfusi, catat tanda vital.", True
    if req["status"] == S.REQ_SIAP:
        return "siap", "Ambil darah di bank darah dengan formulir; cocokkan identitas dan QR.", True
    if sample in (S.SAMPLE_ULANG, S.SAMPLE_DISCREPANCY):
        return "sampel", "Sampel ditolak: ambil ulang sampel pasien dan kirim lagi.", True
    if sample == S.SAMPLE_BELUM:
        return "sampel", "Ambil sampel darah pasien, beri label, lalu kirim ke bank darah.", True
    if sample == S.SAMPLE_DIKIRIM:
        return "sampel", "Sampel sudah dikirim, menunggu diterima bank darah.", False
    return "proses", "Bank darah sedang melakukan crossmatch.", False


def page_papan() -> None:
    me = U.user()
    unit = U.ward_unit(me) or me.get("service_unit")
    U.page_title("Papan permintaan", f"Semua permintaan aktif {unit} dan langkah berikutnya", "Add-on · Ruangan")
    if not unit:
        U.md(I.empty("Akun ini tidak terhubung ke unit layanan"))
        return
    reqs = D.ward_active_requests(unit)
    staged = [(r, *_stage(r)) for r in reqs]
    _cards([("Permintaan aktif", len(reqs), unit),
            ("CITO", sum(1 for r in reqs if r["priority"] == "CITO"), "diproses lebih dulu"),
            ("Perlu tindakan Anda", sum(1 for *_x, act in staged if act), "lihat kotak berwarna"),
            ("Selesai hari ini", D.ward_done_today(unit), "permintaan")])
    st.write("")
    if not reqs:
        U.md(I.empty("Tidak ada permintaan aktif", "Permintaan baru dibuat dari menu Permintaan darah unit."))
        return
    columns = st.columns(len(STAGES))
    for column, (key, label, color) in zip(columns, STAGES):
        items = [x for x in staged if x[1] == key]
        with column:
            U.md(f"<div class='ax-col-head' style='--sc:{color}'>{U.esc(label)}<span>{len(items)}</span></div>")
            if not items:
                U.md("<div class='ax-col-empty'>Kosong</div>")
            for req, _key, nxt, act in items:
                prog = req["progress"]
                done = min(prog["issued"], req["quantity"])
                pct = round(done * 100 / req["quantity"]) if req["quantity"] else 0
                cito = " cito" if req["priority"] == "CITO" else ""
                badge = U.chip("CITO", "red") if cito else ""
                who = "Anda" if act else "Bank darah"
                U.md(f"<div class='ax-req{cito}' style='--sc:{color}'><div class='ax-req-id'>{U.esc(req['id'])} {badge}</div>"
                     f"<div class='ax-req-p'>{U.esc(req['patient_name'])} · {U.esc(req['mrn'])}</div>"
                     f"<div class='ax-req-p'><b>{U.esc(req['abo'])}{U.esc(req['rhesus'])} {U.esc(req['component'])}</b> × "
                     f"{req['quantity']} · {U.esc(U.fmt_time(req['created_at']))}</div>"
                     f"<div class='ax-mini'><i style='width:{pct}%'></i></div>"
                     f"<div class='ax-req-p' style='font-size:.72rem'>{done}/{req['quantity']} kantong dikeluarkan</div>"
                     f"<div class='ax-req-next'><b>{who}:</b> {U.esc(nxt)}</div></div>")
                if U.has_page("permintaan") and st.button("Buka detail", key=f"ax_pp_{req['id']}", width="stretch",
                                                          icon=":material/open_in_new:"):
                    st.session_state["focus_request"] = req["id"]
                    U.go("permintaan")
    st.caption("Urutan: CITO lebih dulu, lalu yang paling lama diajukan. Detail lengkap dan tindakan tetap di menu "
               "Permintaan darah unit, Sampel pasien, serta Serah terima & transfusi.")


# ==========================================================================
# B11 Kebutuhan stok RS (UTD PMI)
# ==========================================================================
NEED_TONE = {"Habis": "red", "Kritis": "red", "Waspada": "amber", "Aman": "green", "Data kurang": "gray"}


def page_kebutuhan() -> None:
    me = U.user()
    supplier = me.get("service_unit") or ""
    U.page_title("Kebutuhan stok RS", "Golongan dan komponen yang menipis di bank darah rumah sakit", "Add-on · UTD PMI")
    try:
        import bdrs_perkiraan as F  # memakai perhitungan Perkiraan stok yang sama
    except ImportError:
        U.md(I.empty("Modul perkiraan stok tidak tersedia"))
        return
    rows, days = F.stock_forecast(14)
    stock = S.stock_by_group()
    threshold = S.get_settings()["low_stock_threshold"]
    urgent = [r for r in rows if r["status"] in ("Habis", "Kritis", "Waspada")]
    open_req = D.supply_open(supplier) if supplier else []
    _cards([("Stok tersedia RS", sum(stock.values()), "kantong, semua golongan"),
            ("Komponen kritis", len(urgent), "habis/kritis/waspada menurut perkiraan"),
            ("Golongan menipis", sum(1 for g in S.BLOOD_GROUPS if stock.get(g, 0) <= threshold), f"stok ≤ {threshold}"),
            ("Permintaan terbuka", len(open_req), "dari RS ke " + (supplier or "UTD"))])
    st.write("")
    tiles = []
    for group in S.BLOOD_GROUPS:
        n = stock.get(group, 0)
        level = S.stock_level(n, threshold)
        css = "ax-tile" + (" out" if level == "Habis" else " low" if level == "Menipis" else "")
        tiles.append(f"<div class='{css}'>{I.blood_badge(group, 50)}<div><div class='ax-tile-n' style='font-size:2.2rem'>{n}"
                     f"</div><div class='ax-tile-s'>{U.esc(level)}</div></div></div>")
    U.md(f"<div class='ax-mon-grid'>{''.join(tiles)}</div>")
    st.write("")
    left, right = st.columns([3, 2])
    with left:
        with U.panel("ax_need_tbl", "Perkiraan kebutuhan per komponen", f"Berdasarkan pemakaian {days} hari terakhir"):
            if urgent:
                U.md("".join(
                    f"<div class='li'><span><span class='li-main'>{U.esc(r['group'])} {U.esc(r['component'])}</span><br>"
                    f"<span class='li-sub'>stok {r['available']} · pakai ±{r['average']}/hari · cukup "
                    f"{'–' if r['days_cover'] is None else str(r['days_cover']) + ' hari'}</span></span>"
                    f"{U.chip(r['status'], NEED_TONE.get(r['status']))}</div>" for r in urgent))
            else:
                U.md(I.empty("Belum ada komponen kritis menurut perkiraan",
                             "Golongan dengan stok rendah tetap ditandai kuning/merah di kotak atas."))
    with right:
        with U.panel("ax_need_open", "Permintaan stok yang belum selesai"):
            if not open_req:
                U.md(I.empty("Tidak ada permintaan terbuka"))
            for r in open_req:
                U.md(f"<div class='li'><span><span class='li-main'>{U.esc(r['id'])}</span><br><span class='li-sub'>"
                     f"{U.esc(r['grp'])} {U.esc(r['component'])} × {r['quantity']}</span></span>"
                     f"<span>{U.chip(r['priority'])} {U.chip(r['status'])}</span></div>")
            if U.has_page("pmi_permintaan") and st.button("Tanggapi di Permintaan stok", icon=":material/inbox:",
                                                          key="ax_need_go", width="stretch"):
                U.go("pmi_permintaan")
    st.caption("Hanya angka stok agregat, tanpa data pasien. Permintaan resmi tetap lewat menu Permintaan stok. "
               "Berbagi data stok ke UTD perlu disetujui pihak rumah sakit.")


# ==========================================================================
# Pendaftaran halaman
# ==========================================================================
# (kunci, judul, ikon, fungsi, bagian menu, role yang boleh membuka) — format sama dengan PAGE_DEFS di simrs.py
ADDON_PAGES: list[tuple[str, str, str, Callable[[], None], str, set]] = [
    ("peta-penyimpanan", "Peta penyimpanan", ":material/kitchen:", page_peta, "Operasional BDRS", BDRS | {S.ROLE_ADMIN}),
    ("kalender-kedaluwarsa", "Kalender kedaluwarsa", ":material/calendar_month:", page_kalender, "Operasional BDRS",
     BDRS | {S.ROLE_ADMIN}),
    ("ringkasan-shift", "Ringkasan shift", ":material/summarize:", page_ringkasan, "Operasional BDRS", BDRS),
    ("checklist-harian", "Checklist harian", ":material/checklist:", page_checklist, "Operasional BDRS", BDRS),
    ("mode-monitor", "Mode monitor", ":material/tv:", page_monitor, "Pelacakan", BDRS | {S.ROLE_ADMIN}),
    ("analitik", "Analitik & tren", ":material/insights:", page_analitik, "Manajemen", BDRS | {S.ROLE_ADMIN}),
    ("papan-permintaan", "Papan permintaan", ":material/view_kanban:", page_papan, "Ruangan", set(S.WARD_ROLES)),
    ("kebutuhan-stok", "Kebutuhan stok RS", ":material/bloodtype:", page_kebutuhan, "UTD PMI", {S.ROLE_PMI}),
    ("bantuan", "Pusat bantuan", ":material/help:", page_bantuan, "Akun", ALL),
    ("tentang", "Tentang project", ":material/info:", page_tentang, "Akun", ALL),
]


def _fallback_wrap(fn: Callable[[], None], me: dict) -> Callable[[], None]:
    def runner() -> None:
        U.inject_css()
        U.show_flash()
        fn()
    runner.__name__ = f"ax_{fn.__name__}"
    return runner


def add_to_sections(sections: dict[str, list], me: dict, wrap: Callable | None) -> None:
    """Menambahkan halaman add-on yang boleh dibuka role ini ke menu simrs.py."""
    for key, title, icon, fn, section, roles in ADDON_PAGES:
        if me["role"] not in roles or key in U.PAGES:
            continue
        runner = (wrap or _fallback_wrap)(fn, me)
        page = st.Page(runner, title=title, icon=icon, url_path=key)
        U.PAGES[key] = page
        sections.setdefault(section, []).append(page)
