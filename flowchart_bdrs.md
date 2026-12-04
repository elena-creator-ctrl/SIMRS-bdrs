# Flowchart Modul BDRS dan Blood Tracking SIMRS

Dokumen ini menggambarkan alur konseptual pelayanan Bank Darah Rumah Sakit (BDRS) dan pelacakan kantong darah. Alur harus disesuaikan dengan SOP rumah sakit, kebijakan UTD pemasok, serta keputusan tenaga medis berwenang sebelum diterapkan.

## Diagram 1 — Permintaan dan Transfusi (alur normal)

Tujuan: menggambarkan perjalanan order darah dari dokter sampai transfusi dan penutupan administrasi kantong. Titik verifikasi identitas dan kecocokan pasien-kantong ditandai sebagai titik kritis keselamatan.

```mermaid
flowchart TD
  subgraph sgDokter["Dokter/Ruangan"]
    A([Mulai]) --> B[/Order darah: pasien, diagnosis, golongan, komponen, jumlah, urgensi, indikasi, Hb/trombosit/]
    B --> C{Order lengkap dan indikasi jelas?}
    C -- "Tidak" --> C1[Perbaiki order atau konsultasi dokter]
    C1 --> B
    C -- "Ya" --> D1{Informed consent tersedia?}
    D1 -- "Tidak" --> D2[Lengkapi consent atau tunda transfusi]
    D2 --> E([Order siap diproses])
    D1 -- "Ya" --> E
    E --> Z{Reaksi transfusi terjadi?}
    Z -- "Ya" --> Z1[Hentikan transfusi dan ikuti alur reaksi transfusi]
    Z1 --> END([Selesai dengan tindak lanjut hemovigilans])
    Z -- "Tidak" --> T[/Dokumentasi klinis transfusi/]
    T --> END2([Transfusi selesai])
  end
  subgraph sgPerawat["Perawat"]
    E --> F[Ambil sampel dan label di sisi pasien]
    F --> F1{Identitas pasien dan label cocok?}
    F1 -- "Tidak" --> F2[Batalkan sampel dan ambil ulang]
    F2 --> F
    F1 -- "Ya" --> F3[/Kirim sampel ke BDRS/]
    F3 --> K1[Terima kantong dengan verifikasi dua petugas]
    K1 --> K2{Identitas pasien, label, dan kantong cocok?}
    K2 -- "Tidak" --> K3[Karantina kantong dan hubungi BDRS]
    K3 --> E
    K2 -- "Ya" --> K4[Mulai transfusi dan catat tanda vital sebelum transfusi]
    K4 --> K5[Monitor 15 menit pertama, berkala, dan sesudah transfusi]
    K5 --> K6{Kondisi stabil untuk melanjutkan?}
    K6 -- "Tidak" --> Z
    K6 -- "Ya" --> K7{Komponen sudah habis atau dihentikan sesuai instruksi?}
    K7 -- "Tidak" --> K5
    K7 -- "Ya" --> K8{Sisa kantong atau produk perlu dikembalikan?}
    K8 -- "Ya" --> K9[Kembalikan ke BDRS untuk evaluasi penyimpanan]
    K9 --> T
    K8 -- "Tidak" --> K10[Buang sesuai prosedur dan dokumentasikan]
    K10 --> T
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    F3 --> G[Terima sampel dan verifikasi identitas serta kelayakan]
    G --> G1{Sampel layak?}
    G1 -- "Tidak" --> G2[Tolak dan beri notifikasi alasan ke ruangan]
    G2 --> F2
    G1 -- "Ya" --> H[Pemeriksaan ABO/Rhesus, skrining antibodi, dan crossmatch]
    H --> H1{Crossmatch kompatibel?}
    H1 -- "Tidak" --> H2[Tahan unit dan ikuti pemeriksaan lanjutan]
    H2 --> H
    H1 -- "Ya" --> I[Reservasi kantong, cetak label dan formulir serah terima]
    I --> J[/Kantong siap diserahkan/]
    K9 --> L1{Kantong masih dalam batas penyimpanan dan layak?}
    L1 -- "Ya" --> L2[Kembalikan ke stok sesuai prosedur]
    L2 --> L3[Catat hasil pengembalian]
    L1 -- "Tidak" --> L4[Karantina atau musnahkan dengan pencatatan]
    L3 --> T
    L4 --> T
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    B -.-> S1[Catat order, consent, waktu, dan petugas]
    F3 -.-> S2[Catat penerimaan dan status sampel]
    H -.-> S3[Simpan hasil uji, lot reagen, alat, dan operator]
    I -.-> S4[Ubah status unit menjadi Direservasi dan catat audit]
    J -.-> S5[Catat serah terima, dua petugas, waktu, lokasi, dan barcode]
    K4 -.-> S6[Catat monitoring tanda vital dan waktu transfusi]
    T -.-> S7[Catat hasil, reaksi, pengembalian/pemusnahan, serta billing]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class F1,K1,K2 critical;
```

## Diagram 2 — Penerimaan dan Stok Darah

Tujuan: menggambarkan pengadaan unit dari UTD PMI, pemeriksaan penerimaan, penyimpanan, pemantauan, dan pengendalian kedaluwarsa. Rentang suhu di dalam diagram merupakan parameter awal dari kebutuhan, dan wajib dikonfirmasi pada SOP serta spesifikasi komponen.

```mermaid
flowchart TD
  subgraph sgUTD["UTD PMI"]
    A([Mulai]) --> B[BDRS meminta stok sesuai kebutuhan]
    B --> C[UTD menyiapkan dan mengirim kantong beserta dokumen]
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    C --> D[Terima kiriman dan ukur/cek suhu transportasi]
    D --> E[Periksa fisik, label, kedaluwarsa, dokumen, dan hasil skrining IMS]
    E --> F{Semua kriteria penerimaan terpenuhi?}
    F -- "Tidak" --> G[Pisahkan unit dan catat alasan penolakan]
    G --> H[/Berita acara dan permintaan retur ke UTD/]
    H --> I{UTD menyetujui retur?}
    I -- "Ya" --> J[Kirim kembali dengan dokumentasi]
    I -- "Tidak" --> K[Karantina dan eskalasi untuk keputusan penanggung jawab]
    J --> Z([Penerimaan ditutup])
    K --> Z
    F -- "Ya" --> M[Registrasi nomor kantong, golongan, komponen, volume, kedaluwarsa, asal UTD]
    M --> N[Simpan sesuai komponen dan alat penyimpanan tervalidasi]
    N --> O{Kondisi suhu dalam rentang?}
    O -- "Tidak" --> P[Alarm; karantina unit terdampak dan evaluasi petugas]
    P --> Q{Unit dinyatakan layak setelah evaluasi?}
    Q -- "Tidak" --> R[Pisahkan untuk pemusnahan dengan berita acara]
    Q -- "Ya" --> N
    R --> Z
    O -- "Ya" --> S[Monitoring suhu, stok minimum, dan kedaluwarsa]
    S --> T{Stok mencapai minimum?}
    T -- "Ya" --> B
    T -- "Tidak" --> V{Ada unit hampir kedaluwarsa?}
    V -- "Ya" --> W[Berikan peringatan dan prioritaskan sesuai kebijakan]
    V -- "Tidak" --> X[Stok tersedia dan termonitor]
    W --> Y{Unit kedaluwarsa atau rusak?}
    X --> Y
    Y -- "Ya" --> R
    Y -- "Tidak" --> S
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    B -.-> S1[Catat permintaan, persetujuan, jumlah, dan komunikasi]
    D -.-> S2[Catat suhu transportasi, waktu, penerima, dan hasil inspeksi]
    M -.-> S3[Rekam identitas unit dan dokumen sumber]
    N -.-> S4[Catat lokasi penyimpanan dan rentang suhu komponen]
    O -.-> S5[Catat log sensor dan alarm di luar rentang]
    S -.-> S6[Hitung stok minimum dan peringatan kedaluwarsa]
    R -.-> S7[Catat alasan, petugas, saksi, dan berita acara]
  end
  subgraph sgPerawat["Perawat"]
    P1[Terima notifikasi bila unit terkait pasien perlu ditahan] --> P2[Koordinasi penggantian unit bila diperlukan]
  end
  subgraph sgDokter["Dokter/Ruangan"]
    P2 --> P3{Kebutuhan klinis masih ada?}
    P3 -- "Ya" --> P4[Perbarui permintaan darah]
    P3 -- "Tidak" --> P5[Tutup kebutuhan]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class E,F,O,P critical;
```

Rentang acuan awal dalam kebutuhan: WB/PRC 2–6 °C, FFP −30 °C atau lebih dingin, dan TC pada suhu ruang dengan agitator. Validasi rentang, alarm, masa simpan, dan tindakan saat penyimpangan harus dilakukan oleh penanggung jawab BDRS.

## Diagram 3 — Blood Tracking (siklus hidup kantong)

Tujuan: menetapkan siklus status kantong yang dapat ditelusuri dengan barcode/QR dan merekam tiap perubahan sebagai audit log. Pelacakan dua arah mendukung penelusuran dari donor ke pasien dan dari pasien kembali ke donor/unit sumber.

```mermaid
flowchart TD
  subgraph sgUTD["UTD PMI"]
    A([Mulai]) --> B[/Kirim kantong dan identitas donor tersandi/]
    B --> C{Ada pemberitahuan recall dari donor?}
    C -- "Ya" --> R[Terbitkan daftar unit donor terdampak]
    C -- "Tidak" --> D[Konfirmasi data asal unit]
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    D --> E[Scan barcode/QR dan verifikasi nomor kantong]
    E --> F[Status Diterima]
    F --> G[Status Tersedia setelah inspeksi dan registrasi]
    G --> H{Ada order yang memenuhi syarat?}
    H -- "Ya" --> I[Status Direservasi dan tautkan pasien/order]
    H -- "Tidak" --> G
    I --> J[Status Crossmatch]
    J --> K{Crossmatch kompatibel?}
    K -- "Tidak" --> K1[Status Karantina atau Ditolak; pemeriksaan lanjutan]
    K1 --> K2{Unit dapat dipulihkan ke stok?}
    K2 -- "Ya" --> K3[Status Tersedia setelah otorisasi]
    K2 -- "Tidak" --> K4[Status Dimusnahkan atau dikembalikan ke UTD]
    K3 --> G
    K4 --> Z([Siklus unit ditutup])
    K -- "Ya" --> L[Status Siap Diserahkan]
    L --> M[Status Diserahkan dengan scan dan verifikasi penerima]
    M --> N{Transfusi dimulai?}
    N -- "Ya" --> O[Status Ditransfusikan]
    O --> P{Transfusi selesai?}
    P -- "Ya" --> Q[Status Selesai]
    P -- "Tidak" --> Q1{Unit dikembalikan dalam batas dan kondisi layak?}
    Q1 -- "Ya" --> Q2[Status Dikembalikan ke stok setelah evaluasi dan otorisasi]
    Q1 -- "Tidak" --> Q3[Status Karantina lalu musnahkan bila tidak layak]
    Q2 --> G
    Q3 --> Z
    N -- "Tidak" --> Q1
    R --> R1[Telusuri semua komponen dari donor yang sama]
    R1 --> R2[Tandai unit terkait sebagai Ditarik dan blokir distribusi]
    R2 --> R3[Telusuri pasien penerima dan notifikasi tim klinis]
    R3 --> R4{Unit sudah ditransfusikan?}
    R4 -- "Ya" --> R5[Tindak lanjut pasien dan hemovigilans]
    R4 -- "Tidak" --> R6[Karantina, retur, atau musnahkan sesuai keputusan]
    R5 --> Z
    R6 --> Z
    G --> C
    G --> E1{Kedaluwarsa atau rusak?}
    E1 -- "Ya" --> E2[Status Kedaluwarsa atau Karantina]
    E2 --> E3{Layak dipulihkan?}
    E3 -- "Ya" --> G
    E3 -- "Tidak" --> K4
    E1 -- "Tidak" --> H
  end
  subgraph sgPerawat["Perawat"]
    M --> P1[Scan unit di sisi pasien sebelum mulai]
    P1 --> P2[Dokumentasikan penggunaan, waktu, dan hasil]
  end
  subgraph sgDokter["Dokter/Ruangan"]
    R3 --> D1[Evaluasi klinis pasien terdampak]
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    E -.-> S1[Validasi barcode/QR dan keunikan nomor kantong]
    F -.-> S2[Catat status, waktu, petugas, lokasi, sumber]
    I -.-> S2
    J -.-> S2
    L -.-> S2
    M -.-> S2
    O -.-> S2
    Q -.-> S2
    R2 -.-> S3[Audit log recall, blokir, unit terkait, dan pasien]
    S4[Telusur donor ke pasien atau pasien ke donor] --> S5[/Laporan rantai ketertelusuran/]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class E,P1,M,R2 critical;
```

### Transisi status yang diizinkan

| Status asal | Status tujuan yang diizinkan | Kondisi utama |
|---|---|---|
| Diterima | Tersedia, Ditolak, Karantina | Inspeksi dan registrasi selesai |
| Tersedia | Direservasi, Kedaluwarsa, Karantina, Ditarik | Unit layak dan belum kedaluwarsa |
| Direservasi | Crossmatch, Tersedia, Karantina | Order aktif; pembatalan melepas reservasi setelah evaluasi |
| Crossmatch | Siap Diserahkan, Karantina, Ditolak | Hasil kompatibel atau perlu investigasi |
| Siap Diserahkan | Diserahkan, Tersedia, Karantina | Verifikasi serah terima dan status kondisi |
| Diserahkan | Ditransfusikan, Dikembalikan ke stok, Karantina | Scan di sisi pasien atau evaluasi pengembalian |
| Ditransfusikan | Selesai, Karantina | Dokumentasi selesai atau investigasi reaksi |
| Kedaluwarsa | Dimusnahkan | Tidak boleh kembali ke stok untuk digunakan |
| Karantina | Tersedia, Ditolak, Dikembalikan ke UTD, Dimusnahkan | Hanya setelah keputusan dan otorisasi terdokumentasi |
| Ditarik | Karantina, Dikembalikan ke UTD, Dimusnahkan | Unit diblokir; tindak lanjut recall tercatat |
| Ditolak | Dikembalikan ke UTD, Dimusnahkan | Berdasar kesepakatan dan keputusan penanggung jawab |
| Dikembalikan ke stok | Tersedia, Karantina | Harus lulus evaluasi batas waktu dan kondisi penyimpanan |

Transisi yang dilarang oleh sistem meliputi: melewati crossmatch untuk alur rutin, mengubah unit Ditransfusikan/Selesai menjadi Tersedia, menghapus riwayat status, serta melepas status Karantina/Ditarik tanpa otorisasi dan alasan. Override darurat harus memakai alur dan kewenangan khusus.

## Diagram 4 — Darurat/Cito

Tujuan: menggambarkan pelepasan darah ketika waktu klinis tidak memungkinkan pemeriksaan lengkap. Pemilihan unit emergensi, persetujuan dokter penanggung jawab, serta dokumentasi tanggung jawab harus ditetapkan dalam SOP rumah sakit.

```mermaid
flowchart TD
  subgraph sgDokter["Dokter/Ruangan"]
    A([Mulai]) --> B{Kondisi memenuhi kriteria cito?}
    B -- "Tidak" --> C[Gunakan alur permintaan normal]
    C --> Z([Selesai melalui alur normal])
    B -- "Ya" --> D1[Ajukan permintaan emergensi dan alasan klinis]
    D1 --> D2{MTP perlu diaktifkan?}
    D2 -- "Ya" --> D3[Aktifkan protokol transfusi masif dan tetapkan kebutuhan komponen]
    D2 -- "Tidak" --> D4[Dokter penanggung jawab menyetujui pelepasan emergensi]
    D3 --> D4
    D4 --> D5{Persetujuan dan dokumen tanggung jawab lengkap?}
    D5 -- "Tidak" --> D6[Hubungi dokter penanggung jawab dan lengkapi otorisasi]
    D6 --> D4
    D5 -- "Ya" --> E([Otorisasi emergensi tercatat])
    E --> K{Hasil pemeriksaan lanjutan sesuai?}
    K -- "Tidak" --> K1[Evaluasi klinis segera dan ubah terapi sesuai dokter]
    K1 --> K2[Dokumentasikan dampak serta konsultasi transfusionis/BDRS]
    K2 --> K3([Tindak lanjut pasien dan hemovigilans])
    K -- "Ya" --> K4[Teruskan transfusi sesuai instruksi dan monitor]
    K4 --> K5([Tutup episode emergensi])
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    E --> F{Golongan pasien telah diketahui dan tervalidasi?}
    F -- "Tidak" --> G[Pilih unit emergensi sesuai kebijakan rumah sakit]
    F -- "Ya" --> H[Pilih unit sesuai golongan tersedia dan kompatibilitas yang diketahui]
    G --> I[Scan unit, periksa identitas, kedaluwarsa, dan kondisi]
    H --> I
    I --> J{Unit memenuhi syarat pelepasan emergensi?}
    J -- "Tidak" --> J1[Cari unit alternatif dan eskalasi ke UTD PMI]
    J1 --> I
    J -- "Ya" --> J2[Labeli status emergensi dan serahkan dengan dokumen]
    J2 --> J3[Kerjakan ABO/Rh, skrining antibodi, dan crossmatch paralel]
    J3 --> J4{Hasil tersedia?}
    J4 -- "Tidak" --> J5[Lanjutkan pemeriksaan dan komunikasikan perkiraan waktu]
    J5 --> J4
    J4 -- "Ya" --> K
    D3 --> L1[Koordinasi ketersediaan komponen dengan UTD PMI]
    L1 --> L2{Stok cukup untuk kebutuhan protokol?}
    L2 -- "Tidak" --> L3[Hubungi UTD PMI dan rencanakan pasokan bertahap]
    L3 --> L4[Perbarui dokter tentang ketersediaan]
    L4 --> L5{Dokter melanjutkan protokol?}
    L5 -- "Ya" --> L1
    L5 -- "Tidak" --> Z
    L2 -- "Ya" --> I
  end
  subgraph sgPerawat["Perawat"]
    J2 --> P1[Verifikasi dua petugas pasien dan kantong di sisi pasien]
    P1 --> P2{Identitas cocok?}
    P2 -- "Tidak" --> P3[Tahan transfusi dan klarifikasi ke BDRS]
    P3 --> P1
    P2 -- "Ya" --> P4[Mulai transfusi dan lakukan monitoring ketat]
    P4 --> K4
  end
  subgraph sgUTD["UTD PMI"]
    L1 --> U1[Konfirmasi stok dan waktu pasok]
    U1 --> L2
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    D1 -.-> S1[Catat urgensi, alasan, peminta, waktu, dan persetujuan]
    J2 -.-> S2[Catat unit, status emergensi, penerima, dan dokumen]
    J3 -.-> S3[Catat pemeriksaan paralel dan hasil susulan]
    D3 -.-> S4[Catat aktivasi MTP, komponen, rasio sesuai protokol lokal]
  end
  subgraph sgPasien["Pasien"]
    P4 --> PA1[Pasien menerima transfusi dengan observasi klinis]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class D5,I,P1,P2 critical;
```

## Diagram 5 — Penolakan dan Masalah Sampel

Tujuan: memastikan sampel yang tidak aman atau tidak memenuhi syarat tidak dipakai untuk uji kompatibilitas. Alur juga menangani masa berlaku sampel dan perbedaan golongan darah terhadap riwayat sebelumnya.

```mermaid
flowchart TD
  subgraph sgPerawat["Perawat"]
    A([Mulai]) --> B[Ambil dan labeli sampel di sisi pasien]
    B --> C[/Kirim sampel ke BDRS/]
    H --> H1[Terima notifikasi penolakan dan alasan]
    H1 --> H2[Verifikasi pasien lalu ambil sampel baru]
    H2 --> B
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    C --> D[Periksa hemolisis, label, identitas, volume, tabung, waktu, dan masa berlaku]
    D --> E{Semua kriteria sampel terpenuhi?}
    E -- "Tidak" --> F[Tolak sampel dan catat kriteria gagal]
    F --> H
    E -- "Ya" --> I{Pasien baru ditransfusi/hamil atau sampel melewati masa berlaku?}
    I -- "Ya" --> F
    I -- "Tidak" --> J[Uji golongan ABO/Rhesus dan bandingkan dengan riwayat]
    J --> K{Ada discrepancy dengan riwayat?}
    K -- "Ya" --> L[Tahan proses dan verifikasi identitas serta hasil terdahulu]
    L --> M{Discrepancy terselesaikan?}
    M -- "Tidak" --> N[Kirim pemeriksaan lanjutan dan konsultasikan penanggung jawab]
    N --> O{Penanggung jawab menyetujui hasil?}
    O -- "Tidak" --> H
    O -- "Ya" --> P[Lanjutkan pemeriksaan kompatibilitas]
    M -- "Ya" --> P
    K -- "Tidak" --> P
    P --> Q([Sampel dapat diproses])
  end
  subgraph sgDokter["Dokter/Ruangan"]
    F --> D1[Evaluasi urgensi klinis dan rencana pengambilan ulang]
    D1 --> D2{Transfusi tetap diperlukan?}
    D2 -- "Ya" --> H
    D2 -- "Tidak" --> D3[Tutup order atau revisi sesuai kondisi]
    D3 --> Z([Selesai])
    N --> D4[Terima informasi discrepancy atau keterlambatan]
    D4 --> D5[Konfirmasi data klinis dan riwayat transfusi/kehamilan]
    D5 --> L
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    B -.-> S1[Catat waktu pengambilan, label, pengambil, dan identitas]
    F -.-> S2[Catat alasan penolakan dan notifikasi]
    I -.-> S3[Hitung masa berlaku sampel berdasar kebijakan lokal]
    L -.-> S4[Catat discrepancy, hasil verifikasi, operator, dan otorisasi]
  end
  subgraph sgPasien["Pasien"]
    H2 --> PA1[Identitas pasien dikonfirmasi sebelum pengambilan ulang]
  end
  subgraph sgUTD["UTD PMI"]
    N --> U1{Perlu rujukan pemeriksaan?}
    U1 -- "Ya" --> U2[Kirim sampel sesuai rantai pengawasan]
    U1 -- "Tidak" --> U3[Proses lokal dilanjutkan]
    U2 --> O
    U3 --> O
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class B,D,E,I,L critical;
```

## Diagram 6 — Crossmatch Tidak Cocok dan Pemeriksaan Lanjutan

Tujuan: mengarahkan hasil inkompatibel, antibodi terdeteksi, DAT positif, atau golongan sulit ke proses investigasi dan komunikasi klinis. Komponen khusus hanya dipesan berdasarkan kebutuhan klinis dan ketersediaan tervalidasi.

```mermaid
flowchart TD
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    A([Mulai]) --> B[Crossmatch atau pemeriksaan pra-transfusi]
    B --> C{Hasil kompatibel dan tidak ada temuan khusus?}
    C -- "Ya" --> D[Reservasi unit dan proses serah terima]
    D --> Z([Selesai melalui alur normal])
    C -- "Tidak" --> E[Tahan pelepasan unit; verifikasi hasil dan identitas]
    E --> F{Antibodi terdeteksi, DAT positif, atau golongan sulit?}
    F -- "Tidak" --> G[Ulangi pemeriksaan sesuai prosedur dan evaluasi sumber ketidakcocokan]
    G --> H{Masalah terselesaikan?}
    H -- "Ya" --> B
    H -- "Tidak" --> I[Identifikasi antibodi dan konsultasi penanggung jawab]
    F -- "Ya" --> I
    I --> J{Pemeriksaan khusus dapat dilakukan lokal?}
    J -- "Ya" --> K[Kerjakan identifikasi antibodi, DAT, atau resolusi golongan]
    J -- "Tidak" --> L1[Rujuk pemeriksaan atau minta dukungan UTD PMI]
    K --> M{Kantong kompatibel ditemukan?}
    L1 --> M
    M -- "Ya" --> N[Dokumentasikan dasar pemilihan dan otorisasi]
    N --> D
    M -- "Tidak" --> O[Teruskan pencarian unit dan eskalasi klinis]
    O --> P{Komponen khusus diperlukan?}
    P -- "Ya" --> Q[Spesifikasikan irradiated/leukodepleted/washed/neonatus-pediatrik sesuai instruksi]
    P -- "Tidak" --> R[Evaluasi pilihan dan risiko bersama dokter]
    Q --> S{Unit khusus tersedia?}
    S -- "Ya" --> K
    S -- "Tidak" --> L1
    R --> T{Dokter menentukan transfusi tetap diperlukan?}
    T -- "Ya" --> O
    T -- "Tidak" --> U[Tunda atau ubah rencana transfusi]
    U --> Z
  end
  subgraph sgDokter["Dokter/Ruangan"]
    E --> D1[Terima notifikasi ketidakcocokan dan estimasi keterlambatan]
    D1 --> D2[Konfirmasi urgensi, riwayat klinis, dan alternatif]
    D2 --> O
    R --> D3[Putuskan alternatif atau tunda berdasarkan evaluasi klinis]
    D3 --> T
  end
  subgraph sgUTD["UTD PMI"]
    L1 --> U1[Terima permintaan pemeriksaan atau komponen khusus]
    U1 --> U2{Dapat menyediakan dukungan/unit?}
    U2 -- "Ya" --> U3[Kirim hasil atau unit dengan dokumentasi]
    U2 -- "Tidak" --> U4[Informasikan kendala dan opsi rujukan]
    U3 --> M
    U4 --> O
  end
  subgraph sgPerawat["Perawat"]
    N --> P1[Terima informasi unit kompatibel telah tersedia]
    U --> P2[Perbarui rencana perawatan bila transfusi ditunda]
  end
  subgraph sgPasien["Pasien"]
    P1 --> PA1[Pasien menerima tindakan sesuai rencana yang disetujui]
    P2 --> PA2[Pasien dipantau selama penundaan/perubahan rencana]
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    E -.-> S1[Catat hasil inkompatibel dan blokir unit]
    I -.-> S2[Catat pemeriksaan lanjut, lot reagen, operator, dan otorisasi]
    O -.-> S3[Catat komunikasi, permintaan UTD, waktu, dan keputusan]
    Q -.-> S4[Catat spesifikasi komponen khusus]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class E,I,N critical;
```

## Diagram 7 — Pembatalan dan Perubahan Kondisi Pasien

Tujuan: mengelola pembatalan order, perpindahan ruangan, pasien pulang/meninggal, serta pengembalian unit setelah reservasi atau serah terima. Unit yang telah keluar dari kontrol suhu harus dievaluasi terhadap batas waktu lokal sebelum dapat digunakan kembali.

```mermaid
flowchart TD
  subgraph sgDokter["Dokter/Ruangan"]
    A([Mulai]) --> B{Ada perubahan kondisi atau order dibatalkan?}
    B -- "Tidak" --> Z([Lanjutkan alur transfusi])
    B -- "Ya" --> C[Catat alasan: batal, pindah, pulang, atau meninggal]
    C --> D1{Pasien pindah ruangan?}
    D1 -- "Ya" --> D2[Perbarui lokasi dan tim penanggung jawab]
    D1 -- "Tidak" --> D3[Konfirmasi order dibatalkan atau kebutuhan selesai]
    D2 --> E[Kirim pembaruan ke BDRS dan perawat]
    D3 --> E
  end
  subgraph sgPerawat["Perawat"]
    E --> F{Kantong sudah diserahkan ke ruangan?}
    F -- "Tidak" --> G[Konfirmasi pembatalan ke BDRS]
    F -- "Ya" --> H[Amankan kantong dan hubungi BDRS untuk pengembalian]
    H --> I[Catat waktu keluar dari penyimpanan dan kondisi unit]
    I --> J[/Kembalikan dengan scan serah terima/]
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    G --> K[Lepas reservasi setelah validasi order]
    K --> L1{Kantong masih di penyimpanan terkendali?}
    J --> M{Batas waktu di luar penyimpanan belum terlampaui dan kondisi baik?}
    L1 -- "Ya" --> N[Kembalikan ke Tersedia setelah pemeriksaan]
    L1 -- "Tidak" --> O[Karantina dan evaluasi atau musnahkan]
    M -- "Ya" --> N
    M -- "Tidak" --> O
    N --> Z
    O --> O1{Penanggung jawab menyatakan layak?}
    O1 -- "Ya" --> N
    O1 -- "Tidak" --> O2[Musnahkan atau retur sesuai prosedur dan berita acara]
    O2 --> Z
  end
  subgraph sgUTD["UTD PMI"]
    O2 --> U1{Unit perlu diretur ke UTD?}
    U1 -- "Ya" --> U2[Koordinasikan retur dan dokumen]
    U1 -- "Tidak" --> U3[Terima laporan pemusnahan]
    U2 --> Z
    U3 --> Z
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    C -.-> S1[Catat pembatalan/perubahan lokasi, alasan, peminta, waktu]
    K -.-> S2[Catat pelepasan reservasi dan transisi status]
    I -.-> S3[Hitung waktu di luar penyimpanan dan blokir bila melewati batas]
    J -.-> S4[Catat rantai serah terima dan kondisi]
    O2 -.-> S5[Catat pemusnahan/retur, saksi, dan berita acara]
  end
  subgraph sgPasien["Pasien"]
    D2 --> P1[Pasien pindah dengan kebutuhan klinis diperbarui]
    D3 --> P2[Status pelayanan pasien diperbarui]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class I,J,M critical;
```

## Diagram 8 — Reaksi Transfusi dan Hemovigilans

Tujuan: menetapkan respons awal terhadap dugaan reaksi, pemeriksaan ulang, investigasi, pelaporan, dan recall. Penanganan pasien mengikuti keputusan klinis tenaga medis dan prosedur kegawatdaruratan rumah sakit.

```mermaid
flowchart TD
  subgraph sgPerawat["Perawat"]
    A([Mulai transfusi]) --> B{Ada tanda/gejala reaksi?}
    B -- "Tidak" --> C[Monitor sesuai jadwal dan dokumentasikan]
    C --> D{Transfusi selesai tanpa reaksi?}
    D -- "Ya" --> Z([Tutup episode transfusi])
    D -- "Tidak" --> B
    B -- "Ya" --> E[Hentikan transfusi, pertahankan akses IV, panggil dokter]
    E --> F[Periksa ulang identitas pasien dan kantong dengan dua petugas]
    F --> G[/Kirim kantong, set, dan sampel pasca-transfusi ke BDRS/]
  end
  subgraph sgDokter["Dokter/Ruangan"]
    E --> H[Tangani pasien dan nilai derajat klinis]
    H --> I{Reaksi ringan, sedang, atau berat?}
    I -- "Ringan" --> J[Tata laksana dan observasi sesuai keputusan dokter]
    I -- "Sedang" --> K[Tata laksana dan evaluasi lanjutan]
    I -- "Berat" --> L[Tangani sebagai kegawatdaruratan dan stabilisasi pasien]
    J --> M{Transfusi boleh dilanjutkan?}
    K --> M
    L --> M
    M -- "Ya" --> N[Keputusan dokter terdokumentasi dan instruksi pemantauan]
    M -- "Tidak" --> O[Hentikan episode transfusi dan tentukan alternatif]
    N --> Z
    O --> Z
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    G --> P1[Terima komponen dan sampel serta verifikasi identitas]
    P1 --> P2[Pemeriksaan ulang, termasuk clerical check dan uji yang relevan]
    P2 --> P3{Ada ketidaksesuaian atau bukti reaksi?}
    P3 -- "Ya" --> P4[Investigasi penyebab dan klasifikasikan jenis reaksi]
    P3 -- "Tidak" --> P5[Dokumentasikan hasil negatif dan lanjutkan evaluasi klinis]
    P4 --> P6{Perlu pelaporan/eskalasi?}
    P5 --> P6
    P6 -- "Ya" --> P7[Laporkan ke UTD PMI dan komite/tim transfusi]
    P6 -- "Tidak" --> P8[Tutup investigasi lokal dengan alasan]
    P7 --> P9{Ada sinyal recall atau donor belakangan positif?}
    P8 --> Z
    P9 -- "Ya" --> Q[Telusuri semua komponen dari donor yang sama]
    P9 -- "Tidak" --> R[Finalisasi laporan hemovigilans]
    Q --> Q1[Tandai unit terkait Ditarik/Karantina dan blokir distribusi]
    Q1 --> Q2[Telusuri pasien terdampak dan koordinasikan tindak lanjut]
    Q2 --> R
    R --> Z
  end
  subgraph sgUTD["UTD PMI"]
    P7 --> U1[Terima laporan dan evaluasi informasi donor/komponen]
    U1 --> U2{UTD mengeluarkan recall atau tindak lanjut?}
    U2 -- "Ya" --> Q
    U2 -- "Tidak" --> R
  end
  subgraph sgPasien["Pasien"]
    H --> PA1[Pasien menerima tata laksana dan observasi]
    Q2 --> PA2[Pasien/penerima terdampak dihubungi untuk tindak lanjut klinis]
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    E -.-> S1[Catat waktu henti, gejala, tindakan, dan petugas]
    F -.-> S2[Catat verifikasi dua petugas dan identitas unit]
    P2 -.-> S3[Catat pemeriksaan ulang dan hasil investigasi]
    P4 -.-> S4[Catat klasifikasi, derajat, imputabilitas sesuai kebijakan]
    Q1 -.-> S5[Audit log recall, unit turunan donor, lokasi, dan pasien]
    C -.-> S6[Catat monitoring dan flag near miss bila kejadian nyaris cedera]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class E,F,P1,Q1 critical;
```

## Diagram 9 — Administrasi dan Mutu

Tujuan: merangkum billing/penjaminan, kendali akses, QC, kalibrasi, dan prosedur downtime. Alur ini mendukung proses klinis dan tidak boleh menunda keputusan medis emergensi yang mengikuti kebijakan khusus.

```mermaid
flowchart TD
  subgraph sgDokter["Dokter/Ruangan"]
    A([Mulai episode pelayanan]) --> B[Masukkan order dan indikasi klinis]
    B --> C{Pengguna memiliki hak membuat order?}
    C -- "Tidak" --> C1[Tolak akses dan arahkan ke pengguna berwenang]
    C1 --> Z([Akses ditutup])
    C -- "Ya" --> D[Order diteruskan ke proses BDRS]
  end
  subgraph sgPerawat["Perawat"]
    D --> E[Catat pengambilan, bedside ID, pemberian, monitoring, dan pengembalian]
    E --> F{Sistem tersedia?}
    F -- "Ya" --> G[Catat langsung pada SIM RS]
    F -- "Tidak" --> H[Gunakan formulir/manual downtime bernomor dan tanda tangan]
    H --> I[Simpan dokumen dan daftar transaksi untuk rekonsiliasi]
  end
  subgraph sgBDRS["Petugas BDRS/Laboratorium"]
    D --> J[Petugas melakukan pemeriksaan dan pencatatan hasil]
    J --> K{Hak akses sesuai tindakan?}
    K -- "Tidak" --> K1[Tolak tindakan dan eskalasi ke supervisor]
    K1 --> Z
    K -- "Ya" --> M[Proses pemeriksaan dengan reagen/alat]
    M --> N{QC reagen dan alat valid?}
    N -- "Tidak" --> O[Hentikan penggunaan, investigasi, kalibrasi/perawatan, ulang QC]
    O --> P1{QC lulus?}
    P1 -- "Tidak" --> O
    P1 -- "Ya" --> M
    N -- "Ya" --> Q[Validasi hasil dan simpan lot, masa berlaku, QC, operator]
    Q --> R{Tindakan administrasi berupa pemusnahan?}
    R -- "Ya" --> R1{Hak pemusnahan dan saksi terpenuhi?}
    R1 -- "Tidak" --> R2[Tahan pemusnahan dan minta otorisasi/saksi]
    R2 --> R1
    R1 -- "Ya" --> R3[Catat alasan, otorisasi, saksi, dan berita acara]
    R -- "Tidak" --> S[Teruskan pelayanan]
    R3 --> S
  end
  subgraph sgSistem["Sistem (SIM RS)"]
    G --> T[Validasi kelengkapan transaksi dan hitung billing]
    Q --> T
    T --> U{Penjaminan umum, BPJS, atau asuransi valid?}
    U -- "Tidak" --> V[Masukkan status pending dan minta verifikasi administrasi]
    U -- "Ya" --> W[Posting biaya pengolahan darah sesuai konfigurasi]
    V --> U
    W --> X[Simpan rekam audit yang tidak dapat dihapus pengguna biasa]
    Z1[Pulihkan sistem] --> Y[Rekonsiliasi formulir downtime dengan transaksi SIM RS]
    I --> Z1
    F -.-> Z2[Catat insiden downtime, waktu mulai, dampak, dan pemulihan]
    X --> Z3{Audit log diminta pengguna berwenang?}
    Z3 -- "Ya" --> Z4[Tampilkan log sesuai hak akses dan catat akses]
    Z3 -- "Tidak" --> Z5[Batasi akses log]
    Z4 --> Z6([Proses administrasi selesai])
    Z5 --> Z6
  end
  subgraph sgUTD["UTD PMI"]
    Q --> U1{Ada biaya/konfirmasi pasokan dari UTD?}
    U1 -- "Ya" --> U2[Catat dokumen pasokan dan tagihan terkait]
    U1 -- "Tidak" --> U3[Lanjutkan pencatatan lokal]
    U2 --> T
    U3 --> T
  end
  subgraph sgPasien["Pasien"]
    W --> PA1[Penjaminan dan rincian biaya tercatat pada episode pasien]
  end
  classDef critical fill:#ffe0b2,stroke:#c2410c,stroke-width:3px;
  class C,K,N,R1,X critical;
```

## Daftar Asumsi

- SOP lokal belum tersedia; alur merupakan rancangan analisis dan bukan instruksi klinis operasional.
- Rumah sakit memiliki penanggung jawab BDRS, dokter penanggung jawab klinis, serta petugas berwenang untuk otorisasi hasil dan pelepasan unit.
- Istilah UTD PMI digunakan untuk pemasok/pusat transfusi sesuai konteks pengguna; hubungan pasokan dan mekanisme retur perlu dikonfirmasi.
- Hasil pemeriksaan, identitas unit, status, waktu, lokasi, petugas, dan audit log disimpan dalam SIM RS dengan jejak perubahan.
- Identifikasi pasien menggunakan sekurang-kurangnya dua identitas sesuai kebijakan rumah sakit; bedside labeling dan verifikasi dua petugas mengikuti kebijakan setempat.
- Kebutuhan menyebut WB/PRC 2–6 °C, FFP −30 °C atau lebih dingin, dan TC suhu ruang dengan agitator; angka dan cara pemantauan harus divalidasi terhadap SOP serta spesifikasi komponen/peralatan.
- Pelepasan emergensi, pilihan O Rh negatif/O untuk golongan yang belum diketahui, MTP, masa berlaku sampel, batas waktu kantong di luar penyimpanan, dan keputusan pengembalian tidak ditetapkan di sini karena bergantung pada SOP dan penilaian medis.
- Istilah “hasil skrining IMS” mengikuti dokumen penerimaan dari pemasok dan harus diselaraskan dengan terminologi serta kebijakan laboratorium setempat.
- Komponen khusus dan pemeriksaan rujukan bergantung pada kemampuan laboratorium dan ketersediaan UTD.
- Penyebutan regulasi khusus tidak dicantumkan; nama regulasi yang nantinya dimasukkan harus diverifikasi sebelum publikasi.

## Daftar Pertanyaan Validasi

### Untuk petugas BDRS dan analis laboratorium

- Apa kriteria penerimaan/penolakan sampel, jenis tabung, volume minimum, dan cara identifikasi pasien yang berlaku?
- Berapa masa berlaku sampel pra-transfusi, dan kapan pasien yang baru transfusi atau hamil wajib memberikan sampel baru?
- Bagaimana alur penyelesaian discrepancy ABO/Rhesus, hasil DAT positif, antibodi, dan golongan sulit?
- Siapa yang berwenang memvalidasi crossmatch dan melepas unit, termasuk saat emergensi?
- Berapa batas waktu kantong boleh berada di luar penyimpanan terkendali, dan kondisi apa yang mengharuskan karantina atau pemusnahan?
- Bagaimana pemeriksaan suhu saat penerimaan, rentang/alarm penyimpanan per komponen, interval pencatatan, serta prosedur saat listrik/peralatan gagal?
- Bagaimana kebijakan retur dari ruangan, retur ke UTD, pemusnahan, saksi, dan berita acara?
- Bagaimana daftar komponen khusus, pemeriksaan QC reagen/alat, kalibrasi, serta kriteria lulus QC?
- Barcode/QR apa yang digunakan, apakah nomor kantong unik lintas fasilitas, dan data donor apa yang dapat diterima untuk traceability?

### Untuk dokter

- Elemen minimum order dan indikasi klinis apa yang harus wajib diisi?
- Bagaimana kriteria cito, tata cara persetujuan pelepasan darah emergensi, pilihan unit ketika golongan belum diketahui, dan dokumen tanggung jawab?
- Kapan MTP diaktifkan, bagaimana rasio dan urutan komponen, serta siapa yang mengoordinasikan komunikasi dengan BDRS/UTD?
- Bagaimana pemantauan tanda vital dan respons untuk reaksi transfusi, klasifikasi derajat, pelaporan, serta keputusan melanjutkan transfusi?
- Siapa yang menetapkan kebutuhan irradiated, leukodepleted, washed, dan komponen neonatus/pediatrik?

### Untuk perawat dan ruangan

- Bagaimana dua identitas pasien diverifikasi saat pengambilan sampel dan sebelum transfusi?
- Siapa dua petugas untuk serah terima, informasi apa yang wajib dicocokkan, dan bagaimana dokumentasi pemantauan?
- Bagaimana komunikasi perubahan ruangan, pembatalan, pasien pulang/meninggal, dan pengembalian unit?
- Formulir, nomor, penyimpanan, dan batas waktu input untuk prosedur manual ketika SIM RS down?

### Untuk administrasi, mutu, dan TI

- Bagaimana pemetaan billing dan penjaminan umum/BPJS/asuransi, termasuk biaya pengolahan dan koreksi transaksi?
- Matriks hak akses apa yang berlaku untuk membuat order, melakukan/validasi crossmatch, menyerahkan, memusnahkan, serta melihat audit log?
- Berapa lama audit log dan dokumen transfusi disimpan, siapa dapat mengaksesnya, dan bagaimana ekspor untuk audit?
- Bagaimana alur rekonsiliasi data downtime, kontrol duplikasi nomor kantong/transaksi, dan pencatatan koreksi?
- Regulasi serta standar yang berlaku untuk BDRS, transfusi, rekam medis, mutu, dan pelaporan hemovigilans apa yang harus dicantumkan setelah diverifikasi?

## Daftar Kebutuhan Data

| Entitas | Field utama |
|---|---|
| Pasien | Nomor rekam medis, nama, tanggal lahir, jenis kelamin, dua identitas verifikasi, lokasi/perawatan |
| Episode/order transfusi | ID order, pasien, dokter peminta, diagnosis, indikasi, Hb/trombosit, komponen, jumlah, urgensi, waktu, status, alasan batal |
| Persetujuan | Status informed consent, waktu, pemberi penjelasan, pasien/wali, dokumen |
| Sampel | ID sampel, pasien, jenis tabung, volume, waktu ambil/terima, pengambil, label, kondisi, masa berlaku, status, alasan penolakan |
| Pemeriksaan pra-transfusi | ABO, Rh, skrining antibodi, DAT bila relevan, crossmatch, metode, hasil, interpretasi, operator, validator, waktu |
| Kantong/unit darah | Nomor kantong, donor ID tersandi, golongan, Rh, komponen, volume, tanggal pengambilan/kedaluwarsa, asal UTD, hasil skrining/dokumen, status |
| Penyimpanan | Lokasi/perangkat, rentang target, sensor, suhu, waktu baca, alarm, tindakan korektif, unit terdampak |
| Reservasi dan serah terima | ID order, ID kantong, waktu reservasi/serah, lokasi asal/tujuan, petugas pemberi/penerima, hasil scan, kondisi, tanda tangan |
| Transfusi | Waktu mulai/selesai, volume, tanda vital per waktu, petugas, hasil, penghentian, sisa kantong, status episode |
| Reaksi/hemovigilans | Gejala, waktu, derajat/jenis, tindakan, pemeriksaan investigasi, hasil, pelaporan, near miss, pasien/unit terdampak |
| Recall/traceability | Donor tersandi, unit turunan, pemicu, waktu, status blokir, lokasi unit, pasien penerima, notifikasi, tindak lanjut |
| Pengembalian/pemusnahan | Alasan, waktu keluar penyimpanan, waktu kembali, kondisi, keputusan kelayakan, otorisasi, saksi, berita acara, tujuan retur |
| UTD/pasokan | Identitas fasilitas, permintaan, pengiriman, suhu transportasi, dokumen, komunikasi, retur, biaya |
| Reagen/alat/QC | ID alat, lokasi, kalibrasi, pemeliharaan, nama reagen, lot, kedaluwarsa, kontrol QC, hasil, operator, tindakan korektif |
| Pengguna dan audit log | User ID, peran/hak akses, aksi, objek, nilai sebelum/sesudah, waktu, lokasi/perangkat, alasan override |
| Billing/penjamin | Episode, jenis penjamin, kode tarif, biaya pengolahan, status verifikasi, posting, koreksi, dokumen pendukung |
| Downtime | Waktu mulai/selesai, alasan, layanan terdampak, nomor formulir, pencatat, transaksi manual, rekonsiliasi, verifikator |

## Cara melihat render Mermaid di VS Code

1. Pasang ekstensi **Markdown Preview Mermaid Support** dari marketplace VS Code.
2. Buka file `flowchart_bdrs.md`.
3. Buka preview Markdown dengan **Ctrl+Shift+V** (Windows/Linux) atau **Cmd+Shift+V** (macOS). Untuk preview di samping editor gunakan **Ctrl+K V** (Windows/Linux) atau **Cmd+K V** (macOS).

## Disclaimer

Dokumen ini adalah bahan analisis awal. Dokumen wajib direview tenaga medis berwenang, petugas BDRS/laboratorium, tim mutu, dan pengelola SIM RS serta disesuaikan dengan SOP rumah sakit dan regulasi yang berlaku sebelum dipakai dalam pelayanan nyata. Nama dan ketentuan regulasi harus diverifikasi oleh pihak berwenang sebelum dicantumkan.
