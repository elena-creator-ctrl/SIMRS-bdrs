# SIMRS — Modul BDRS dan Blood Tracking

Prototipe akademik Bank Darah Rumah Sakit berbasis Python, Streamlit, dan SQLite. Semua isi seed adalah data dummy; aplikasi ini bukan sistem klinis dan tidak boleh dipakai untuk keputusan pelayanan nyata.

## Menjalankan lokal di Windows

Buka PowerShell, pindah ke folder proyek, pasang dependensi ke virtual environment proyek, lalu jalankan aplikasi:

```powershell
Set-Location "C:\Users\Shannon Elena\Python"
python -m venv .venv
New-Item -ItemType Directory -Path .streamlit -Force | Out-Null
$env:STREAMLIT_CONFIG_DIR = "$PWD\.streamlit"
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = "false"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run simrs.py
```

Buka URL lokal yang ditampilkan Streamlit, umumnya `http://localhost:8501` (Streamlit dapat memilih port lain bila 8501 sedang dipakai). Bila `.venv` sudah ada, lewati `python -m venv .venv`. Perintah memakai Python virtual environment secara langsung sehingga tidak memerlukan aktivasi PowerShell. `STREAMLIT_CONFIG_DIR` mengarahkan konfigurasi ke folder proyek.

Database `simrs_bdrs.db` dibuat otomatis di folder aplikasi. Jika tabel order atau stok masih kosong, data demo di-seed. Data yang telah ada tidak ditimpa ketika aplikasi dijalankan kembali.

## Menjalankan pengujian alur

```powershell
.\.venv\Scripts\python.exe -m unittest -v test_bdrs_workflow test_streamlit_ui
```

Pengujian membuat database sementara dan menjalankan alur order melalui UI; data demo lokal tidak dihapus atau diubah.

## Deploy ke Streamlit Community Cloud

1. Commit dan push `simrs.py`, `bdrs_store.py`, `flowchart_bdrs.md`, `requirements.txt`, serta `.streamlit/config.toml` ke repository GitHub.
2. Masuk ke [Streamlit Community Cloud](https://share.streamlit.io/) dengan GitHub dan pilih **Create app**.
3. Pilih repository, branch, dan entrypoint `simrs.py`, lalu deploy. Pilih versi Python yang selaras dengan lingkungan pengembangan bila opsi versi ditampilkan.
4. Untuk pembaruan berikutnya, push commit ke branch yang digunakan aplikasi.

Community Cloud memasang dependensi dari `requirements.txt`; pin versi di file tersebut menjaga lingkungan deploy konsisten. Lihat [panduan deploy resmi](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) dan [panduan dependensi](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies).

### Batasan penyimpanan

Database SQLite lokal cocok untuk prototipe/demo. Penyimpanan berkas lokal pada Community Cloud tidak dijamin persisten dan dapat hilang saat aplikasi di-restart atau dipindah. Untuk aplikasi multi-pengguna atau data yang harus bertahan, gunakan database terkelola eksternal dan jangan masukkan data pasien nyata ke prototipe ini. Lihat [dokumentasi resmi koneksi data dan penyimpanan](https://docs.streamlit.io/develop/concepts/connections/connecting-to-data).

## Fitur

- Login username/password dengan hash PBKDF2, tiga akun awal berbasis peran, sesi 30 menit, dan ganti password wajib saat pertama masuk; menu mengikuti peran akun.
- Order darah dengan consent, sampel dan crossmatch, registrasi serta filter stok, serah terima dua petugas, monitoring transfusi, Blood Tracking, audit log, dan sembilan diagram Mermaid.
- Transisi status kantong mengikuti tabel Diagram 3 di `flowchart_bdrs.md`. Transisi yang ditolak tidak mengubah status dan tetap masuk audit log.
- Database menyiapkan seed unit, order, dan sampel saat tabel terkait kosong.

## Batasan prototipe

- Akun awal demo memakai password publik di bawah dan wajib diganti. Belum tersedia administrasi akun, reset password terverifikasi, MFA, atau integrasi SSO/LDAP; ini belum cukup sebagai autentikasi produksi.
- Pemilihan kantong untuk crossmatch memakai exact-match golongan darah dan komponen. Ini bukan algoritme kompatibilitas transfusi yang lengkap.
- Batas stok minimum diset melalui halaman; validasi stok, waktu di luar penyimpanan, pemeriksaan khusus, dan keputusan klinis harus disesuaikan SOP rumah sakit.
- Transisi dan audit didesain untuk demo satu aplikasi lokal; belum ada pengamanan multi-user, backup, atau jaminan durability database produksi.
- Seluruh alur wajib direview tenaga medis berwenang serta disesuaikan dengan SOP dan regulasi sebelum penggunaan nyata.

### Login pertama kali

Database demo otomatis menyiapkan akun berikut jika tabel pengguna masih kosong. Password disimpan sebagai hash dan aplikasi mewajibkan penggantian saat login pertama.

| Username | Password awal | Peran |
|---|---|---|
| `dokter.demo` | `DemoDokter!2026` | Dokter |
| `perawat.demo` | `DemoPerawat!2026` | Perawat |
| `bdrs.demo` | `DemoBDRS!2026` | Petugas BDRS |

Kredensial tersebut hanya untuk data dummy lokal. Jangan deploy dengan akun demo/password awal dan jangan gunakan untuk data pasien nyata.

## Evaluasi kesiapan alur

Aplikasi ini siap dijalankan sebagai demo/pelatihan lokal dengan data dummy. Cakupan aplikasi saat ini belum setara dengan seluruh sembilan diagram spesifikasi:

| Alur | Cakupan aplikasi | Pekerjaan yang masih diperlukan |
|---|---|---|
| Permintaan dan transfusi rutin | Order, consent, sampel, hasil crossmatch, reservasi, dua petugas, tanda vital, hasil, reaksi | Integrasi identitas pasien/gelang, dokumentasi klinis dan billing |
| Penerimaan dan stok | Registrasi, status, lokasi, kedaluwarsa, filter, stok minimum | Dokumen/suhu kiriman, inspeksi rinci, sensor suhu, alarm dan tindakan korektif |
| Blood Tracking | Riwayat status unit, tautan order/pasien, ID donor tersandi; simulasi recall menelusuri semua unit donor, mengarantina/menarik sesuai status, dan mencatat order/pasien terdampak | Notifikasi klinis/UTD otomatis, daftar tindak lanjut pasien, otorisasi recall dan bukti komunikasi |
| Darurat/Cito | Urgensi Cito dicatat pada order | Persetujuan pelepasan emergensi, override berotorisasi, MTP dan rekonsiliasi pemeriksaan |
| Masalah sampel | Tolak dengan alasan dan buat sampel ulang | Identitas dua titik, jenis tabung, waktu ambil, masa berlaku, volume dan kondisi sampel |
| Crossmatch tidak cocok | Keputusan inkompatibel menghentikan pelepasan | Identifikasi antibodi, pemeriksaan lanjutan, validator dan dokumentasi metode/reagen |
| Pembatalan | Batalkan order dan lepaskan unit mengikuti transisi | Pindah ruangan, pasien pulang/meninggal, saksi dan berita acara retur/pemusnahan |
| Reaksi transfusi | Catat uraian, tutup episode aktif dan karantina unit | Investigasi terstruktur, derajat, tindak lanjut pasien, laporan eksternal dan hemovigilans |
| Administrasi dan mutu | Audit log dasar | Pengguna/password, hak akses teruji, QC reagen/alat, downtime, billing, retensi dan ekspor mutu |

### Sebelum pemakaian klinis

- Pemilih peran di sidebar adalah simulasi, bukan login atau kontrol akses. Siapa pun yang dapat membuka aplikasi dapat memilih peran lain.
- SQLite dan penyimpanan berkas lokal ditujukan untuk satu mesin/demo. Community Cloud tidak menjamin berkas lokal tetap ada setelah restart; gunakan database terkelola untuk data yang harus persisten.
- Pencocokan golongan/komponen adalah exact-match untuk demonstrasi, bukan aturan kompatibilitas klinis. Jangan masukkan data pasien atau donor nyata.
- Alur pasien dan produk perlu mempertahankan identifikasi yang benar, pelabelan, dan ketertelusuran dua arah. Aturan teknisnya harus ditetapkan bersama penanggung jawab BDRS, transfusionis, mutu, keamanan informasi, dan tim rekam medis.
- Karena spesifikasi sendiri menandai aturan cito, rentang suhu, masa berlaku sampel, recall, pengembalian, serta retensi audit sebagai keputusan lokal, fitur tersebut tidak boleh diaktifkan dengan asumsi default dari prototipe.
