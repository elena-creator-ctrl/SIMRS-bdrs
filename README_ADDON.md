# Add-on SIMRS BDRS (tambahan tampilan & fitur)

Add-on ini berupa folder `addons/` yang dipasang dari `simrs.py` dengan dua baris
(`import addons` dan `addons.install()`). File lama lainnya tidak berubah.

## Cara menjalankan

```powershell
.\.venv\Scripts\python.exe -m streamlit run simrs.py
```

Cara menjalankan tidak berubah. Database, akun demo, dan semua fitur lama tetap sama.

## File add-on

| File | Isi |
|---|---|
| `addons/__init__.py` | Kait add-on (membungkus `inject_css` dan `st.navigation` dari luar, bisa dilepas) |
| `addons/style.py` | Animasi, interaksi mikro, ilustrasi login, tur pengenalan |
| `addons/drops.py` | Mini karakter tetesan darah di halaman login: berjalan, berlari, melompat, melambai, merayap di pinggir kartu; mata mengikuti kursor |
| `addons/illustrations.py` | Ilustrasi SVG buatan sendiri (login, kondisi kosong, sapaan per role, lencana golongan darah) |
| `addons/data.py` | Query **baca-saja** (hanya `SELECT`) untuk halaman add-on |
| `addons/pages.py` | Halaman baru + daftar `ADDON_PAGES` |
| `addons/checklist.py` | Checklist harian (tabel sendiri `addon_checklist_*`) |
| `tests/test_addons.py` | Uji semua halaman add-on, aplikasi lengkap, sifat baca-saja, dan checklist |
| `README_ADDON.md` | Dokumen ini |

## Yang ditambahkan

**Tampilan (berlaku di semua halaman):** animasi masuk halaman dan kartu, efek hover/tekan tombol,
garis aktif menu berdenyut, ilustrasi kantong darah + QR di halaman login, dan tur pengenalan
per role yang muncul sekali setelah login.

**Halaman baru**

| Halaman | Menu | Role | Data |
|---|---|---|---|
| Peta penyimpanan | Operasional BDRS | Petugas, Kepala, Admin | Baca-saja |
| Kalender kedaluwarsa | Operasional BDRS | Petugas, Kepala, Admin | Baca-saja |
| Ringkasan shift | Operasional BDRS | Petugas, Kepala | Baca-saja |
| Checklist harian | Operasional BDRS | Petugas (centang), Kepala (kelola) | Tabel sendiri `addon_checklist_*` |
| Mode monitor | Pelacakan | Petugas, Kepala, Admin | Baca-saja, refresh 60 detik |
| Analitik & tren | Manajemen | Petugas, Kepala, Admin | Baca-saja |
| Papan permintaan | Ruangan | Dokter, Perawat, Unit Layanan | Baca-saja, hanya permintaan unit sendiri |
| Kebutuhan stok RS | UTD PMI | PMI | Baca-saja, angka stok agregat tanpa data pasien |
| Pusat bantuan | Akun | Semua role | Teks statis |
| Tentang project | Akun | Semua role | Teks statis (`TEAM` di `addons/pages.py` bisa diedit) |

Perkiraan stok dan Suhu penyimpanan **tidak dibuat ulang** karena sudah dikerjakan tim
(`bdrs_perkiraan.py`, `bdrs_suhu.py`). Ringkasan shift ikut membaca catatan suhu bila tabelnya ada.

### Tampilan

- **Mode gelap**: tombol *Mode gelap* di sidebar (semua role). Pilihan tetap aktif saat pindah halaman.
- **Halaman login**: latar dengan ±100 eritrosit tembus pandang (tampak depan & samping; soft pink, dusty rose, blush, pale red) yang tersebar merata dan mengalir ke berbagai arah, plus 3 mini karakter tetesan darah yang beraktivitas di pinggir kartu. Kartu, form, dan ilustrasi kantong darah tetap seperti aslinya; karakter tidak bisa diklik dan tidak menutupi isi kartu.
- **Tampilan HP**: halaman add-on menyesuaikan layar ≤ 900 px dan ≤ 640 px (kalender, peta rak, monitor, papan).

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Semua test lama tetap lolos tanpa diubah, ditambah `tests/test_addons.py`.

## Melepas add-on

Hapus dua baris `import addons` dan `addons.install()` di `simrs.py`, lalu hapus folder `addons/`,
`tests/test_addons.py`, dan `README_ADDON.md`. Aplikasi kembali persis seperti sebelumnya. Tabel `addon_checklist_*` di database tidak dipakai lagi
dan tidak mengganggu tabel lain.

## Catatan

- Nilai shift (07.00 / 14.00 / 21.00) dan daftar tugas checklist adalah **contoh**, sesuaikan dengan SOP.
- Keterangan suhu tiap alat di Peta penyimpanan hanya penanda tampilan; acuan resmi tetap SOP dan `bdrs_suhu.py`.
- Seluruh data tetap dummy.
