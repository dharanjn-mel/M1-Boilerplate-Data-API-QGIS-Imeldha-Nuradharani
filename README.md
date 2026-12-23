# M1 Boilerplate Data API – QGIS

## Pertanyaan Pemahaman
### 1. Beda `/locate`, `/search`, dan `/regions`
- `/locate` — berbasis koordinat (`lat`, `lon`): mengembalikan `hierarchy` level 0 sampai `matched_level` dan `boundary_status`; untuk menjawab "titik ini masuk wilayah mana?".
- `/search` — berbasis nama (`q`): daftar datar wilayah yang namanya cocok; untuk mencari kode jika hanya tahu nama wilayahnya.
- `/regions` — katalog wilayah ber-pagination dengan filter `parent`/`level`, tanpa geometri; dipakai script ini untuk menelusuri anak wilayah. Polygon-nya diambil dari `/boundaries`.

### 2. Mengapa `code` dibaca bersama versi rilis?
Karena `code` hanya bermakna dalam satu rilis; kuncinya pasangan (rilis, `code`). Kode bisa ada di satu rilis tetapi tidak di rilis lain (`34` ada di `2027.Q1`, tetapi `not_found` di `2098.Q4`), ketersediaan batas bisa berbeda (`11.01.02` punya polygon di `2027.Q1`, tetapi `boundary_unavailable` di `2026.Q4`), dan geometri bisa berubah antar rilis (changelog `2027.Q1`: 102 kab/kota sebelumnya menyimpang >20%). Karena itu respons selalu membawa `meta.release`, dan script menyimpannya di `informasi_sumber` (dapat dipin lewat `release=`/`PIN_RELEASE`).

### 3. Mengapa `/locate` bisa berhenti di `matched_level: 3`?
matched_level itu level paling dalam yang berhasil dicocokkan API untuk titik tersebut. Kalau hasilnya 3, artinya titiknya baru bisa dipastikan masuk kecamatan, belum sampai desa/kelurahan. Penyebabnya ada dua:
- Diminta berhenti di level 3. Kalau pakai level=3, API cuma mengembalikan sampai kecamatan. Contoh: titik di Yogyakarta dengan level=3 berhenti di Danurejan (34.71.04); tanpa level, titik yang sama bisa sampai Suryatmajan (level 4).
- Batas desanya belum tersedia. Kecamatan Kluet Utara (11.01.02) punya 21 desa di /regions, tapi /boundaries cuma 20 fitur (without_boundary: 1), karena desa 11.01.02.2018 belum punya polygon (has_boundary: false). Jadi titik di area desa itu hanya bisa dicocokkan sampai kecamatannya (11.01.02).

### 4. Beda `boundary_unavailable`, `outside_coverage`, dan `not_found`
Ketiganya sama-sama membalas HTTP 404, tetapi artinya berbeda.
1. boundary_unavailable berarti wilayahnya ada, tetapi di rilis itu belum punya polygon — misalnya desa 11.01.02.2018 yang has_boundary: false, atau kecamatan 11.01.02 yang belum punya polygon di 2026.Q4 tetapi sudah ada di 2027.Q1.
2. outside_coverage hanya muncul di /locate: yang dicari adalah titik koordinat, dan titiknya berada di luar cakupan rilis (contoh: lat=0, lon=0).
3. not_found berarti wilayah dengan kode itu tidak ada di rilis yang diminta — bisa karena kodenya salah, atau kodenya hanya ada di rilis lain (misalnya 34 ada di 2027.Q1, tetapi tidak ada di 2098.Q4).