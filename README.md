# M1 Boilerplate Data API – QGIS

## 1. Cara Menjalankan

**Persiapan**
1. Salin `.env.example` menjadi `.env`, lalu isi `API_BASE_URL` dan `API_KEY`. File `.env` sudah dilindungi `.gitignore` — jangan diunggah.
2. Pasang pustaka di Python bawaan QGIS:
   ```powershell
   & "C:\Program Files\QGIS 3.44.9\apps\Python312\python.exe" -m pip install requests python-dotenv
   ```

**Uji koneksi API (opsional)**
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run_qgis.ps1 .\scripts\test_api.py
```

**Muat batas wilayah (utama)**
1. Buka QGIS 3.44.9 → `Plugins > Python Console > Show Editor` → buka `scripts/muat_batas_wilayah.py`.
2. Atur konfigurasi di bagian atas script:
   ```python
   PARENT = "34"       # kode wilayah induk (34 = DIY, 11 = Aceh)
   LEVEL_ANAK = 2      # 1 provinsi, 2 kab/kota, 3 kecamatan, 4 desa/kelurahan
   DETAIL = "simple"   # "simple" (default) atau "full"
   ```
   `PARENT` harus induk langsung dari `LEVEL_ANAK`: `"34"` + `2` → 5 kab/kota DIY; `"34.04"` + `3` → kecamatan di Sleman.
3. **Save (Ctrl+S)** lalu **Run (F5)**.

Hasil:
- Layer `Batas <parent> level <level>` (EPSG:4326) tampil di atas basemap OSM.
- GeoPackage `C:\Users\user\qgis-sandbox\batas_<parent>_L<level>.gpkg` berisi `batas_wilayah`, `informasi_sumber` (atribusi, disclaimer, release), dan style.
- Ringkasan jumlah fitur, atribusi, disclaimer, dan status batas tampil di console.

**Versi Processing Toolbox (opsional)**
Processing → Toolbox → Python → Add Script to Toolbox… → pilih `scripts/muat_batas_wilayah_processing.py`, lalu jalankan **Muat batas wilayah (HI Spatial)**. Syarat: `scripts/muat_batas_wilayah.py` tetap satu folder dengannya.

## 2. Endpoint yang Dipakai

Base URL: `https://sandbox-api.hispatial.id/v1`, autentikasi header `X-API-Key` dari `.env`.

| Endpoint | Parameter | Fungsi |
|---|---|---|
| `GET /regions` | `parent`, `level`, `page`, `limit=100` | daftar anak wilayah + `pagination.total` sebagai pembanding |
| `GET /boundaries` | `parent`, `level`, `detail=simple`, `page`, `limit=100` | poligon + atribut `code`, `name`, `level`, `boundary_status`, `source`, `source_date` + `pagination.without_boundary` |

Aturan yang dipatuhi:
- Semua halaman diambil sampai habis; `jumlah fitur + without_boundary` harus sama dengan `total` `/regions`.
- `limit` maksimum 100; error 413 → kecilkan `limit`; error 429 → tunggu `Retry-After`.
- `meta.attribution`, `meta.disclaimer`, dan `meta.release` selalu ditampilkan dan disimpan.
- Tidak memakai endpoint lama `/v1/wilayah/*`.

Endpoint lain diuji terpisah di `scripts/test_api.py`: `/regions/{code}`, `/regions/{code}/boundary`, `/regions/{code}/children`, `/locate`, `/search`, `/releases`.

## 3. Tangkapan Layar Hasil
> Gambar disimpan di folder `docs/` dengan nama sesuai tautan di bawah.
1. Script di QGIS Script Editor dan ringkasan hasil di console:
   ![Script Editor dan console](docs/01-script-editor.png)
2. Layer batas wilayah di atas basemap OSM:
   ![Layer batas di atas basemap](docs/02-layer-basemap.png)
3. Tabel atribut layer `batas_wilayah`:
   ![Tabel atribut](docs/03-atribut.png)
4. Isi GeoPackage (`batas_wilayah`, `informasi_sumber`, `layer_styles`):
   ![Isi GeoPackage](docs/04-geopackage.png)

## 4. Pertanyaan Pemahaman

### 4.1 Beda `/locate`, `/search`, dan `/regions`
- `/locate` — berbasis koordinat (`lat`, `lon`): mengembalikan `hierarchy` dari level 0 sampai `matched_level` dan `boundary_status`; untuk menjawab "titik ini masuk wilayah mana?".
- `/search` — berbasis nama (`q`): daftar datar wilayah yang namanya cocok; untuk mencari kode kalau hanya tahu nama wilayahnya.
- `/regions` — katalog wilayah ber-pagination dengan filter `parent`/`level`, tanpa geometri; dipakai script ini untuk menelusuri anak wilayah. Polygon-nya diambil dari `/boundaries`.

### 4.2 Mengapa `code` dibaca bersama versi rilis?
Karena `code` hanya bermakna dalam satu rilis; kuncinya pasangan (rilis, `code`). Kode bisa ada di satu rilis tetapi tidak di rilis lain (`34` ada di `2027.Q1`, tetapi `not_found` di `2098.Q4`), ketersediaan batas bisa berbeda (`11.01.02` punya polygon di `2027.Q1`, tetapi `boundary_unavailable` di `2026.Q4`), dan geometri bisa berubah antar rilis (changelog `2027.Q1`: 102 kab/kota sebelumnya menyimpang >20%). Karena itu respons selalu membawa `meta.release`, dan script menyimpannya di `informasi_sumber` (dapat dipin lewat `release=`/`PIN_RELEASE`).

### 4.3 Mengapa `/locate` bisa berhenti di `matched_level: 3`?
`matched_level` itu level paling dalam yang berhasil dicocokkan API untuk titik tersebut. Kalau hasilnya 3, artinya titiknya baru bisa dipastikan masuk kecamatan, belum sampai desa/kelurahan. Penyebabnya ada dua:
- **Diminta berhenti di level 3.** Kalau pakai `level=3`, API cuma mengembalikan sampai kecamatan. Contoh: titik di Yogyakarta dengan `level=3` berhenti di Danurejan (`34.71.04`); tanpa `level`, titik yang sama bisa sampai Suryatmajan (level 4).
- **Batas desanya belum tersedia.** Kecamatan Kluet Utara (`11.01.02`) punya 21 desa di `/regions`, tetapi `/boundaries` cuma 20 fitur (`without_boundary: 1`), karena desa `11.01.02.2018` belum punya polygon (`has_boundary: false`). Jadi titik di area desa itu hanya bisa dicocokkan sampai kecamatannya (`11.01.02`).

### 4.4 Beda `boundary_unavailable`, `outside_coverage`, dan `not_found`
Ketiganya sama-sama membalas HTTP 404, tetapi artinya berbeda.
1. boundary_unavailable berarti wilayahnya ada, tetapi di rilis itu belum punya polygon — misalnya desa 11.01.02.2018 yang has_boundary: false, atau kecamatan 11.01.02 yang belum punya polygon di 2026.Q4 tetapi sudah ada di 2027.Q1.
2. outside_coverage hanya muncul di /locate: yang dicari adalah titik koordinat, dan titiknya berada di luar cakupan rilis (contoh: lat=0, lon=0).
3. not_found berarti wilayah dengan kode itu tidak ada di rilis yang diminta — bisa karena kodenya salah, atau kodenya hanya ada di rilis lain (misalnya 34 ada di 2027.Q1, tetapi tidak ada di 2098.Q4).
