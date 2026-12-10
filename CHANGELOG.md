# Riwayat Pengembangan SIMRS BDRS

Catatan ini menjelaskan isi commit dari awal proyek, terutama commit berjudul "Add files via upload" yang tidak menjelaskan isinya. Urutan dari yang terlama.

## 4 Desember 2026: Versi awal (Elena)

Repositori dibuat dan versi pertama aplikasi diunggah oleh Elena (`elena-creator-ctrl`) dalam dua commit "Add files via upload":

| Commit | Isi |
|---|---|
| `a9b1650` | `flowchart_bdrs.html`: flowchart alur kerja bank darah dalam bentuk halaman web |
| `0930c7b` | Versi awal aplikasi: `simrs.py` (aplikasi Streamlit), `bdrs_store.py` (backend dan skema database SQLite), `flowchart_bdrs.md` (sembilan flowchart alur kerja), `README.md`, dan `requirements.txt` |

## 5 sampai 6 Desember 2026: Pembangunan ulang sesuai blueprint (Arya)

| Commit | Isi |
|---|---|
| `0dc7c4a` | Pembangunan ulang aplikasi sesuai blueprint dan flowchart: halaman (`bdrs_pages.py`), komponen tampilan (`bdrs_ui.py`), pengembangan backend, tema, logo, serta pengujian alur kerja dan tampilan |
| `61ddfb7` | Perbaikan pemilihan baris tabel saat data berubah |
| `3c1ec11` | Panduan peran, fitur, dan demo (`.docx`) |

## 7 Desember 2026: Penyempurnaan tampilan (Gabby)

| Commit | Isi |
|---|---|
| `75e4e65` | Penyempurnaan tema warna, logo, dan komponen tampilan antarmuka |

## 8 Desember 2026: Fitur baru (Bella)

| Commit | Isi |
|---|---|
| `55b8202`, `34a1d1d`, `ef6c52a` | Fitur perkiraan stok habis (`bdrs_perkiraan.py`), pencatatan suhu penyimpanan (`bdrs_suhu.py`), dan pengujiannya (`tests/test_fitur_baru.py`) |

## 10 Desember 2026: Add-on dan perapian

| Pelaku | Isi |
|---|---|
| Nazwa | Folder `addons/`: peta penyimpanan, kalender kedaluwarsa, ringkasan shift, checklist harian, mode monitor, analitik, ilustrasi, animasi tampilan, dan pengujiannya (`tests/test_addons.py`). Panduan ada di `README_ADDON.md` |
| Elena | Melengkapi `README.md` (struktur kode, deploy Streamlit Cloud, daftar kontributor), menambah `tzdata` di `requirements.txt`, dan memperbaiki `now()` di `bdrs_store.py` agar semua waktu di aplikasi memakai WIB (Asia/Jakarta) saat berjalan di server UTC seperti Streamlit Cloud |
