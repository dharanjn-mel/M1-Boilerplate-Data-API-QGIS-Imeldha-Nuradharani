# M1 Boilerplate Data API – QGIS

## 1. Deskripsi Proyek

Proyek ini merupakan pengembangan template QGIS untuk pengambilan, pengolahan, pemeriksaan kualitas, dan visualisasi data geospasial melalui API.

Pengolahan dilakukan menggunakan Python dan PyQGIS dengan QGIS sebagai perangkat lunak utama untuk pengelolaan data spasial.

## 2. Lingkungan Pengembangan

- QGIS 3.44.9
- Python 3.12
- PyQGIS
- Visual Studio Code
- Requests
- Python-dotenv

## 3. Struktur Proyek

```text
M1_Boilerplate_Data_API_QGIS/
├── .env.example
├── .gitignore
├── README.md
├── run_qgis.ps1
├── test_qgis.py
├── scripts/
│   └── test_api.py
├── data/
└── output/
```

## 4. Panduan Menjalankan Proyek (Maksimal 5 Menit)

### A. Clone Repository

Buka terminal dan jalankan:

```powershell
git clone URL_REPOSITORY
cd M1_Boilerplate_Data_API_QGIS
```

### B. Siapkan Konfigurasi API

Salin file `.env.example` menjadi `.env`.

Pada Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Isi file `.env` dengan Base URL dan API Key yang diperoleh dari mentor.

```dotenv
API_BASE_URL=https://alamat-sandbox/v1
API_KEY=masukkan_api_key
```

Jangan membagikan atau mengunggah file `.env`.

### C. Persiapkan Lingkungan Python

Pastikan QGIS 3.44.9 sudah terinstal.

Instal pustaka yang diperlukan melalui Python bawaan QGIS:

```powershell
& "C:\Program Files\QGIS 3.44.9\apps\Python312\python.exe" -m pip install requests python-dotenv
```

### D. Jalankan Pengujian PyQGIS

Jalankan perintah:

```powershell
.\run_qgis.ps1 .\test_qgis.py
```

Jika berhasil, terminal akan menampilkan informasi inisialisasi PyQGIS dan versi QGIS.

### E. Jalankan Pengujian API

Jalankan:

```powershell
.\run_qgis.ps1 .\scripts\test_api.py
```

Pengujian akan menampilkan status HTTP dan respons dari endpoint API.

**Catatan:** Apabila PowerShell memblokir eksekusi script, jalankan perintah berikut pada terminal yang sama:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 5. Progres Pengerjaan

1. Instalasi dan konfigurasi QGIS 3.44.9.
2. Konfigurasi PyQGIS pada Visual Studio Code.
3. Pembuatan script launcher untuk menjalankan PyQGIS.
4. Pengujian inisialisasi PyQGIS.
5. Instalasi pustaka Requests dan Python-dotenv.
6. Persiapan konfigurasi API melalui file `.env`.
7. Pembuatan script pengujian koneksi API.

## 6. Hasil Pengujian API

Pengujian awal dilakukan terhadap:

- `GET /meta/datasets`
- `GET /wilayah/search`

Kedua endpoint sementara mengembalikan HTTP 404 dengan respons kosong. Ketersediaan endpoint masih perlu dikonfirmasi sebelum pengambilan data dilanjutkan.

## 7. Keamanan Data

- API Key disimpan dalam file `.env`.
- File `.env` tidak boleh diunggah ke repository.
- File `.env.example` digunakan sebagai contoh konfigurasi.
- Kredensial API tidak dicantumkan dalam dokumentasi publik.

## 8. Status Pengerjaan

Tahap persiapan lingkungan pengembangan dan pengujian awal koneksi API telah dilakukan.

Tahapan selanjutnya meliputi pengambilan data administrasi, POI, elevasi, pemeriksaan kualitas data, pengolahan spasial, visualisasi, dan pembuatan layout peta.