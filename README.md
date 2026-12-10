# SIMRS BDRS — Blood Tracking System

Prototipe akademik Bank Darah Rumah Sakit (BDRS) berbasis Python, Streamlit, dan SQLite, mengikuti *Blueprint BDRS Blood Tracking System* dan sembilan flowchart alur kerja. **Seluruh data adalah dummy** — aplikasi ini bukan sistem klinis dan tidak boleh dipakai untuk keputusan pelayanan nyata.

## Menjalankan (Windows / PowerShell)

```powershell
cd "E:\Download new\SIMRS-bdrs"          # sesuaikan dengan lokasi folder proyek
python -m venv .venv                      # lewati bila folder .venv sudah ada
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run simrs.py
```

Buka `http://localhost:8501`. Saat pertama dijalankan, database `bdrs_tracking.db` dibuat otomatis dan diisi data contoh 2 minggu terakhir (beberapa detik). Untuk mengulang dari awal, hentikan aplikasi lalu hapus `bdrs_tracking.db*`. Lokasi database bisa diubah dengan variabel lingkungan `SIMRS_DB_PATH`.

## Akun demo (kata sandi semua: `Demo1234`)

| Username | Peran | Unit / organisasi |
|---|---|---|
| `admin` | Admin SIMRS — kelola akun & hak akses, lihat laporan/audit | — |
| `hendra` | Kepala Bank Darah — persetujuan pemusnahan, laporan, audit | — |
| `dimas`, `sari` | Petugas BDRS — operasional harian | — |
| `arif` / `lina` | Dokter | Instalasi Bedah Sentral / Bangsal Ortopedi |
| `maya` / `bayu` | Perawat | Instalasi Bedah Sentral / Bangsal Ortopedi |
| `ibs` / `bangsal` | Unit Layanan | Instalasi Bedah Sentral / Bangsal Ortopedi |
| `pmi` | UTD PMI — permintaan stok, manifest, retur, recall | UTD PMI Kota (dummy) |

Halaman login punya tombol **Pakai** untuk mengisi akun demo. Akun baru buatan admin wajib mengganti kata sandi saat login pertama. Akun terkunci 15 menit setelah 5 kali salah kata sandi, dan sesi berakhir setelah 30 menit tidak aktif.

## Fitur utama

- **Dashboard real-time:** stok per golongan & komponen, darah masuk/keluar 7 hari, mendekati kedaluwarsa, kantong tersimpan lama (FEFO), dan aktivitas terbaru. Ada versi khusus untuk ruangan dan UTD.
- **Penerimaan batch:** banyak kantong dalam satu formulir, ID unit + QR otomatis per kantong, dan lembar label siap cetak. Kiriman UTD (manifest) diinspeksi per kantong; kantong yang ditolak otomatis diajukan retur.
- **Karantina → pemeriksaan:** kantong baru selalu berstatus Karantina. Hanya hasil *Layak* dengan semua kriteria terpenuhi yang membuat kantong Tersedia. Kantong karantina, kedaluwarsa, atau terkena recall otomatis tidak bisa dialokasikan maupun dikeluarkan.
- **Permintaan → sampel → crossmatch (FEFO) → distribusi:** pengeluaran wajib scan QR kantong (scanner USB, kamera, atau foto) dan checklist verifikasi. Tersedia juga pelepasan darurat CITO dengan crossmatch paralel.
- **Ruangan:** verifikasi dua petugas, tanda vital sebelum/15 menit/sesudah transfusi, pengembalian kantong (batas waktu di luar penyimpanan), dan laporan reaksi.
- **Pengembalian & pemusnahan** (dengan persetujuan Kepala Bank Darah) serta **hemovigilans**.
- **UTD PMI:** tanggapi permintaan stok, input manifest pengiriman, putuskan retur, dan terbitkan recall. Recall memblokir stok, menahan kantong di ruangan, dan memicu lookback pasien.
- **Blood tracking:** timeline per kantong (siapa, kapan, status apa; log append-only), telusur donor ↔ pasien.
- **Perkiraan stok habis:** stok tersedia dibagi rata-rata pemakaian harian (7/14/30 hari). Hanya perkiraan kasar.
- **Suhu penyimpanan:** pencatatan manual suhu kulkas, agitator, dan freezer; di luar batas wajib diisi tindakan dan memicu notifikasi.
- **Notifikasi otomatis:** stok menipis, mendekati/sudah kedaluwarsa, tersimpan lama, karantina terlalu lama, permintaan baru, dan transaksi lain. Ambang dapat diatur.
- **Laporan + ekspor CSV:** stok, penerimaan, pengeluaran, permintaan, kedaluwarsa & pemusnahan, pasokan UTD, hemovigilans, dan riwayat tracking. Tersedia juga audit log.

Hak akses ditegakkan di backend (`bdrs_store.PERMISSIONS`). Dokter, perawat, dan unit layanan hanya melihat data unitnya; akun UTD hanya melihat data UTD-nya.

## Struktur kode

| File | Isi |
|---|---|
| `simrs.py` | Entry point: login, sesi, header, navigasi per peran |
| `bdrs_pages.py` | Semua halaman |
| `bdrs_ui.py` | Komponen tampilan (kartu, timeline, stepper, QR, scanner) dan CSS |
| `bdrs_perkiraan.py` | Perkiraan stok habis (hanya membaca data) |
| `bdrs_suhu.py` | Pencatatan suhu penyimpanan (tabel `suhu_log`) |
| `bdrs_store.py` | Backend: skema SQLite, aturan alur kerja, hak akses, notifikasi, laporan, data contoh |
| `addons/` | Add-on tampilan dan halaman tambahan (lihat [README_ADDON.md](README_ADDON.md)) |
| `assets/` | Logo aplikasi |
| `flowchart_bdrs.html` / `.md` | Sembilan flowchart alur kerja |
| `Panduan_Peran_Fitur_Demo_SIMRS_BDRS.docx` | Panduan peran, fitur, dan skenario demo |
| `.streamlit/config.toml` | Tema warna |
| `tests/` | Uji alur kerja (TC-01–TC-12) dan smoke test tampilan per peran |

## Pengujian

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Pengujian memakai database sementara, sehingga data demo lokal tidak berubah.

## Menjalankan di Streamlit Community Cloud

1. Hubungkan repositori ini ke Streamlit Community Cloud dan pilih `simrs.py` sebagai file utama.
2. Database SQLite di Cloud bersifat sementara dan bisa kembali ke data contoh saat aplikasi dimulai ulang.

## Batasan prototipe

- SQLite lokal hanya untuk demo satu mesin. Belum ada backup, MFA/SSO, integrasi SIMRS induk, maupun sensor suhu.
- Pemilihan kantong memakai kecocokan golongan & komponen yang persis sama, bukan algoritme kompatibilitas klinis lengkap.
- Ambang (kedaluwarsa, masa berlaku sampel, batas waktu di luar penyimpanan, dan lainnya) adalah nilai contoh. Semuanya harus ditetapkan sesuai SOP rumah sakit dan ditinjau tenaga medis berwenang sebelum dipakai.

## Add-on

Tampilan dan fitur tambahan dijelaskan di [README_ADDON.md](README_ADDON.md).

## Kontributor

| Nama | Kontribusi |
|---|---|
| Elena | Pembuat repositori dan versi awal aplikasi: struktur basis data, serta flowchart alur kerja bank darah |
| Arya | Pengembangan ulang aplikasi sesuai blueprint, pengujian alur kerja, serta panduan peran, fitur, dan demo |
| Gabby | Tema warna, logo, dan komponen tampilan antarmuka |
| Bella | Fitur perkiraan stok, pencatatan suhu penyimpanan, dan pengujiannya |
| Nazwa | Add-on peta penyimpanan, kalender kedaluwarsa, analitik, mode monitor, fitur per role, dan peningkatan pengalaman pengguna |

Riwayat lengkap ada di [daftar commit](https://github.com/elena-creator-ctrl/SIMRS-bdrs/commits/main/). Commit awal berjudul "Add files via upload" adalah unggahan versi pertama aplikasi oleh Elena.
