import collections
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

from qgis.core import (
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsFillSymbol,
    QgsJsonUtils,
    QgsLayerMetadata,
    QgsMemoryProviderUtils,
    QgsPalLayerSettings,
    QgsProject,
    QgsRasterLayer,
    QgsRendererCategory,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
    QgsWkbTypes,
    Qgis,
)
from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor, QFont

# ============================== 1. KONFIGURASI ==============================
PARENT = "34.04"             # kode wilayah induk
LEVEL_ANAK = 3            # level anak langsung (1..4)
DETAIL = "simple"         # "simple" (default) atau "full"
LIMIT = 100               # maksimum yang diterima API adalah 100
JEDA_ANTAR_REQUEST = 2.1  # >2 detik agar aman dari 30 request/menit
PIN_RELEASE = ""          # kosong = rilis terbaru; contoh "2027.Q1"
TAMBAH_BASEMAP = True     # tambah OpenStreetMap di bawah layer
TAMPILKAN_LABEL = True
OUTPUT_GPKG = ""          # kosong = ~/qgis-sandbox/batas_<parent>_L<level>.gpkg
# ===========================================================================


def _cari_env():
    """Cari .env (CRLF-safe) tanpa dependensi python-dotenv."""
    kandidat = []
    eksplisit = os.environ.get("HI_SPATIAL_ENV_FILE")
    if eksplisit:
        kandidat.append(os.path.dirname(os.path.abspath(eksplisit)))
    try:
        home_qgis = QgsProject.instance().homePath()
        if home_qgis:
            kandidat.append(home_qgis)
    except Exception:
        pass
    script = globals().get("__file__")
    if script:
        folder_script = os.path.dirname(os.path.abspath(script))
        kandidat.append(folder_script)                     # scripts/
        kandidat.append(os.path.dirname(folder_script))    # root proyek
    kandidat.append(os.getcwd())
    home = os.path.expanduser("~")
    kandidat.append(os.path.join(home, "M1_Boilerplate_Data_API_QGIS"))
    # Cari juga folder proyek varian lain di home (mis. "M1_Boilerplate_Data_API_QGIS - Copy").
    try:
        for nama in sorted(os.listdir(home)):
            if nama.startswith("M1_Boilerplate_Data_API_QGIS"):
                kandidat.append(os.path.join(home, nama))
    except OSError:
        pass

    for folder in [k for k in kandidat if k]:
        path = os.path.join(folder, ".env")
        if not os.path.isfile(path):
            continue
        hasil = {}
        with open(path, encoding="utf-8") as fh:
            for baris in fh:
                baris = baris.strip().replace("\r", "")
                if not baris or baris.startswith("#") or "=" not in baris:
                    continue
                kunci, nilai = baris.split("=", 1)
                hasil[kunci.strip()] = nilai.strip().strip('"').strip("'")
        return hasil, path
    return {}, ""


_ENV, _ENV_PATH = _cari_env()


def _ambil(kunci_env, kunci_env_lama=None):
    """Utamakan environment variable, lalu isi .env."""
    for kunci in (kunci_env, kunci_env_lama):
        if not kunci:
            continue
        nilai = os.environ.get(kunci) or _ENV.get(kunci)
        if nilai:
            return nilai.strip()
    return ""


BASE_URL = _ambil("HI_SPATIAL_BASE_URL", "API_BASE_URL").rstrip("/")
API_KEY = _ambil("HI_SPATIAL_API_KEY", "API_KEY")


class ConfigError(Exception):
    """Kesalahan konfigurasi (ditampilkan sebagai pesan ramah, bukan SystemExit)."""


def _validasi_konfigurasi():
    if not BASE_URL:
        raise ConfigError(
            "BASE_URL belum diatur.\n"
            "Tambahkan di .env:  API_BASE_URL=https://sandbox-api.hispatial.id/v1\n"
            "atau set environment variable HI_SPATIAL_BASE_URL.")
    if not API_KEY:
        raise ConfigError(
            "API_KEY belum diatur.\n"
            "Tambahkan di .env:  API_KEY=hsp_...\n"
            "atau set environment variable HI_SPATIAL_API_KEY.")
    if not BASE_URL.startswith("http"):
        raise ConfigError(f"BASE_URL tidak valid: {BASE_URL!r} (harus dimulai http/https).")
    if not PARENT or not str(PARENT).strip():
        raise ConfigError('PARENT belum diisi. Contoh: PARENT = "11", LEVEL_ANAK = 2.')
    if DETAIL not in ("simple", "full"):
        raise ConfigError(f'DETAIL harus "simple" atau "full", bukan {DETAIL!r}.')


# ================================ 2. HTTP ==================================
class ApiError(Exception):
    """Error API yang sudah dipetakan ke pesan yang bisa dipahami pengguna."""

    def __init__(self, status, code, message):
        self.status = status
        self.code = code
        self.message = message
        super().__init__(message)


def _pesan_ramah(status, code, message):
    if status == 401 or code == "invalid_key":
        return ("API key ditolak (401 invalid_key). Periksa API_KEY di .env; "
                "key hanya ditampilkan sekali saat dibuat.")
    if status == 404 or code == "not_found":
        return f"Wilayah tidak ditemukan (404). {message}"
    if code == "outside_coverage":
        return "Titik di luar cakupan rilis data ini."
    if status == 400 or code == "invalid_params":
        return (f"Parameter tidak valid (400). Periksa PARENT/LEVEL_ANAK/DETAIL. {message}")
    if status == 429 or code == "rate_limited":
        return "Kuota per menit habis (429). Tunggu sesuai header Retry-After lalu jalankan ulang."
    if status == 413 or code == "response_too_large":
        return ("Respons terlalu besar (413 response_too_large). Limit sudah diperkecil "
                "sampai batas minimum; coba DETAIL=simple atau parent yang lebih sempit.")
    if status and status >= 500:
        return f"Server sandbox sedang bermasalah ({status}). Coba lagi nanti."
    return f"Permintaan gagal (HTTP {status}). {message}"


def api_get(path, params=None, maks_percobaan=3):
    """GET JSON. 429 ditunggu sesuai Retry-After; 413 dikembalikan ke pemanggil."""
    url = BASE_URL + path
    if params:
        url += "?" + urllib.parse.urlencode(
            {k: v for k, v in params.items() if v not in (None, "")})
    req = urllib.request.Request(url, headers={
        "X-API-Key": API_KEY,
        "Accept": "application/json",
        # UA default urllib ditolak Cloudflare (error 1010), jadi dikirim eksplisit
        "User-Agent": "QGIS-HI-Spatial-Boilerplate/1.0",
    })
    for percobaan in range(maks_percobaan):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            try:
                body = json.loads(err.read().decode("utf-8"))
            except Exception:
                body = {}
            error = (body or {}).get("error") or {}
            kode = error.get("code")
            if err.code == 429 and percobaan < maks_percobaan - 1:
                try:
                    jeda = float(err.headers.get("Retry-After") or 60)
                except (TypeError, ValueError):
                    jeda = 60.0
                print(f"    429 rate_limited - menunggu Retry-After {jeda:.0f} detik ...")
                time.sleep(jeda)
                continue
            if err.code == 413:
                return 413, body
            raise ApiError(err.code, kode, error.get("message") or "")
        except urllib.error.URLError as err:
            raise ApiError(None, "network", f"Tidak bisa terhubung ke {BASE_URL}: {err.reason}")
    raise ApiError(429, "rate_limited", "Kuota habis berulang kali.")


def _halaman(path, params, halaman, limit):
    print(f"    GET {path} {dict(params, page=halaman, limit=limit)}")
    status, body = api_get(path, dict(params, page=halaman, limit=limit))
    if status != 200:
        error = (body or {}).get("error") or {}
        raise ApiError(status, error.get("code"), error.get("message") or "")
    return body


def ambil_semua_halaman(path, params):
    """Ambil semua halaman; 413 response_too_large -> perkecil limit & ulang."""
    limit = LIMIT
    halaman = 1
    semua = []
    pagination = {}
    meta = {}
    while True:
        try:
            body = _halaman(path, params, halaman, limit)
        except ApiError as err:
            if err.status == 413 or err.code == "response_too_large":
                if limit <= 10:
                    raise
                limit = max(10, limit // 2)
                print(f"      413 response_too_large -> limit {limit}, ulang dari halaman 1")
                semua = []
                halaman = 1
                time.sleep(JEDA_ANTAR_REQUEST)
                continue
            raise
        if not semua and body.get("pagination", {}).get("limit"):
            limit = int(body["pagination"]["limit"])     # server menormalkan limit
        data = body.get("data")
        if isinstance(data, dict) and data.get("type") == "FeatureCollection":
            potong = data.get("features") or []
        elif isinstance(data, list):
            potong = data
        else:
            potong = []
        pagination = body.get("pagination") or pagination
        meta = body.get("meta") or meta
        semua.extend(potong)
        total = pagination.get("total")
        print(f"      -> {len(potong)} item (terkumpul {len(semua)}"
              f"{f' dari {total}' if total is not None else ''})")
        if total is not None and len(semua) >= total:
            break
        if not potong:
            break
        if len(semua) > 200000:
            print("    (berhenti: >200.000 item, periksa filter level)")
            break
        halaman += 1
        time.sleep(JEDA_ANTAR_REQUEST)
    return semua, pagination, meta


# =========================== 3. LAYER & ATRIBUT ============================
def _fields_batas():
    """Atribut wajib tugas: code, name, level, boundary_status, source, source_date."""
    fields = QgsFields()
    fields.append(QgsField("code", QMetaType.Type.QString))
    fields.append(QgsField("name", QMetaType.Type.QString))
    fields.append(QgsField("level", QMetaType.Type.Int))
    fields.append(QgsField("boundary_status", QMetaType.Type.QString))
    fields.append(QgsField("source", QMetaType.Type.QString))
    fields.append(QgsField("source_date", QMetaType.Type.QString))
    return fields


def buat_layer_batas(features, nama_layer):
    fields = _fields_batas()
    layer = QgsMemoryProviderUtils.createMemoryLayer(
        nama_layer, fields,
        geometryType=QgsWkbTypes.MultiPolygon,
        crs=QgsCoordinateReferenceSystem("EPSG:4326"))
    if not layer or not layer.isValid():
        raise RuntimeError("Layer memory gagal dibuat.")

    daftar = []
    for fitur in features:
        geom = QgsJsonUtils.geometryFromGeoJson(json.dumps(fitur.get("geometry") or {}))
        if geom.isEmpty():
            continue
        if QgsWkbTypes.isSingleType(geom.wkbType()):
            geom.convertToMultiType()
        props = fitur.get("properties") or {}
        quality = props.get("quality") or {}
        f = QgsFeature(fields)
        f.setAttributes([
            props.get("code"),
            props.get("name"),
            props.get("level"),
            quality.get("boundary_status"),
            quality.get("source"),
            quality.get("source_date"),
        ])
        f.setGeometry(geom)
        daftar.append(f)
    layer.dataProvider().addFeatures(daftar)
    layer.updateExtents()
    return layer


def gaya_berdasarkan_status(layer):
    """Nilai tambah: warna berbeda untuk boundary_status final vs indicative."""
    renderer = QgsCategorizedSymbolRenderer("boundary_status")
    warna = {
        "final": ("#1f8a4c", "#0f5c32"),
        "indicative": ("#f0a63a", "#8a5a10"),
    }
    for nilai, (isi, garis) in warna.items():
        simbol = QgsFillSymbol.createSimple({
            "color": isi, "outline_color": garis, "outline_width": "0.4"})
        renderer.addCategory(QgsRendererCategory(nilai, simbol, nilai))
    renderer.addCategory(QgsRendererCategory(
        "", QgsFillSymbol.createSimple(
            {"color": "#b0b0b0", "outline_color": "#606060", "outline_width": "0.4"}),
        "(tidak diketahui)"))
    layer.setRenderer(renderer)

    if TAMPILKAN_LABEL:
        try:
            pengaturan = QgsPalLayerSettings()
            pengaturan.fieldName = "name"
            pengaturan.enabled = True
            font = QFont("Arial")
            font.setBold(True)
            fmt = QgsTextFormat()
            fmt.setFont(font)
            fmt.setSize(8)
            fmt.setColor(QColor("#222222"))
            buf = QgsTextBufferSettings()
            buf.setEnabled(True)
            buf.setSize(1.0)
            buf.setColor(QColor("white"))
            fmt.setBuffer(buf)
            pengaturan.setFormat(fmt)
            layer.setLabeling(QgsVectorLayerSimpleLabeling(pengaturan))
            layer.setLabelsEnabled(True)
        except Exception as err:
            print(f"    (label dilewati: {err})")
    layer.setOpacity(0.85)


def tulis_metadata_layer(layer, judul, abstrak, hak, kata_kunci):
    try:
        md = QgsLayerMetadata()
        md.setTitle(judul)
        md.setAbstract(abstrak)
        md.setRights(hak)
        md.setKeywords({"": list(kata_kunci)})
        layer.setMetadata(md)
    except Exception as err:
        print(f"    (metadata layer dilewati: {err})")


# =========================== 4. GEOPACKAGE =================================
def _tulis_gpkg(layer, path, layer_name, mode):
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName = "GPKG"
    opts.layerName = layer_name
    opts.fileEncoding = "UTF-8"
    opts.actionOnExistingFile = mode
    hasil = QgsVectorFileWriter.writeAsVectorFormatV3(
        layer, path, QgsProject.instance().transformContext(), opts)
    if hasil[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"Gagal menulis {layer_name} ke GeoPackage: {hasil[1]}")


def simpan_geopackage(layer, path, info):
    """Simpan layer poligon + tabel atribusi/versi rilis ke satu GeoPackage.

    Ditulis ke berkas sementara lalu dipindah secara atomik. Dengan begitu berkas
    tujuan tidak pernah ditulis ulang saat masih bisa terpegang koneksi SQLite
    lama, yang bisa memunculkan 'unable to open database file' pada QGIS.
    """
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    sementara = path + ".tmp.gpkg"
    for sisa in (sementara, sementara + "-wal", sementara + "-shm",
                 sementara + "-journal"):
        if os.path.exists(sisa):
            os.remove(sisa)
    _tulis_gpkg(layer, sementara, "batas_wilayah",
                QgsVectorFileWriter.CreateOrOverwriteFile)

    fields = QgsFields()
    fields.append(QgsField("kunci", QMetaType.Type.QString))
    fields.append(QgsField("nilai", QMetaType.Type.QString))
    tabel = QgsMemoryProviderUtils.createMemoryLayer("informasi_sumber", fields)
    daftar = []
    for kunci, nilai in info:
        f = QgsFeature(fields)
        f.setAttributes([kunci, "" if nilai is None else str(nilai)])
        daftar.append(f)
    tabel.dataProvider().addFeatures(daftar)
    tabel.updateExtents()
    _tulis_gpkg(tabel, sementara, "informasi_sumber",
                QgsVectorFileWriter.CreateOrOverwriteLayer)

    try:
        os.replace(sementara, path)
    except OSError:
        # Windows kadang menolak replace bila berkas tujuan masih terbuka.
        if os.path.exists(path):
            os.remove(path)
        os.replace(sementara, path)
    return path


# =========================== 5. PETA =======================================
def tambah_basemap(proj):
    url = ("type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png"
           "&zmax=19&zmin=0&crs=EPSG:3857")
    basemap = QgsRasterLayer(url, "OpenStreetMap", "wms")
    if basemap.isValid():
        proj.addMapLayer(basemap)
        return basemap
    print("    (basemap OSM tidak bisa dimuat; layer tetap ditampilkan)")
    return None


def zoom_ke(layer, proj):
    iface = globals().get("iface")
    if iface is None:
        return
    extent = layer.extent()
    if extent.isEmpty():
        return
    extent.grow(max(extent.width(), extent.height()) * 0.05)
    kanvas = iface.mapCanvas()
    crs_kanvas = kanvas.mapSettings().destinationCrs()
    if crs_kanvas.isValid() and crs_kanvas != layer.crs():
        extent = QgsCoordinateTransform(
            layer.crs(), crs_kanvas, proj).transformBoundingBox(extent)
    kanvas.setExtent(extent)
    kanvas.refresh()


# ========================= 6. KETERANGAN SUMBER ============================
def keterangan(meta, fitur, total_wilayah):
    atribusi = meta.get("attribution") or []
    status_hitung = collections.Counter(
        (f.get("properties") or {}).get("quality", {}).get("boundary_status") or "(tidak ada)"
        for f in fitur)
    return {
        "release": meta.get("release"),
        "atribusi": atribusi,
        "disclaimer": meta.get("disclaimer"),
        "status_hitung": dict(status_hitung),
        "total_wilayah": total_wilayah,
    }


# ============================ 7. ALUR UTAMA ================================
def jalankan(parent, level_anak):
    proj = QgsProject.instance()
    nama_layer = f"Batas {parent} level {level_anak}"
    print(f"=== Muat batas wilayah: parent={parent!r}, level_anak={level_anak} ===")
    print(f"    base URL : {BASE_URL}")
    print(f"    .env     : {_ENV_PATH or '(tidak dipakai / dari environment)'}")
    print(f"    detail   : {DETAIL} | limit: {LIMIT} | jeda: {JEDA_ANTAR_REQUEST}s")

    # 1. Daftar anak langsung: sumber angka pembanding + has_boundary
    print("\n[1] Ambil daftar wilayah (/regions) untuk menghitung total")
    wilayah, pag_regions, meta_regions = ambil_semua_halaman(
        "/regions", {"parent": parent, "level": level_anak, "release": PIN_RELEASE})
    total_wilayah = pag_regions.get("total")
    if total_wilayah is None:
        total_wilayah = len(wilayah)
    tanpa_poligon_dari_regions = sum(1 for w in wilayah if not w.get("has_boundary"))
    print(f"    total wilayah : {total_wilayah}"
          f" | has_boundary=false: {tanpa_poligon_dari_regions}")
    if total_wilayah == 0:
        raise SystemExit(
            f"Tidak ada wilayah dengan parent={parent!r} level={level_anak!r}.\n"
            f"parent hanya menyaring anak langsung; cek /regions/{parent}/children "
            f"atau /search?q=... untuk mencari kode yang cocok.")

    # 2. Batas semua halaman
    print("\n[2] Ambil batas semua halaman (/boundaries)")
    fitur, pag_boundaries, meta = ambil_semua_halaman(
        "/boundaries",
        {"parent": parent, "level": level_anak, "detail": DETAIL, "release": PIN_RELEASE})
    if not fitur:
        raise SystemExit("Tidak ada polygon yang dikembalikan /boundaries untuk filter ini.")
    if not meta.get("release"):
        meta["release"] = meta_regions.get("release")
    if not meta.get("attribution"):
        meta["attribution"] = meta_regions.get("attribution") or []
    if not meta.get("disclaimer"):
        meta["disclaimer"] = meta_regions.get("disclaimer")

    # 3. Cek kelengkapan (syarat lulus)
    print("\n[3] Cek kelengkapan")
    total_poligon = pag_boundaries.get("total", len(fitur))
    tanpa_poligon = pag_boundaries.get("without_boundary", 0)
    print(f"    /boundaries total={total_poligon} + without_boundary={tanpa_poligon}"
          f" = {total_poligon + tanpa_poligon}")
    print(f"    /regions total={total_wilayah}"
          f" (has_boundary=false: {tanpa_poligon_dari_regions})")
    if total_poligon + tanpa_poligon == total_wilayah:
        print("    -> COCOK: fitur + tanpa polygon = jumlah wilayah dari /regions")
    else:
        print("    -> TIDAK COCOK: periksa filter parent/level/release")
    if tanpa_poligon_dari_regions != tanpa_poligon:
        print(f"    -> CATATAN: /regions menyebut {tanpa_poligon_dari_regions} tanpa "
              f"boundary, /boundaries menyebut {tanpa_poligon}")

    # 4. Layer EPSG:4326
    print("\n[4] Bangun layer poligon (EPSG:4326)")
    memory = buat_layer_batas(fitur, nama_layer)
    print(f"    fitur terbaca : {memory.featureCount()}")
    if memory.featureCount() == 0:
        raise SystemExit("Semua geometri kosong/tidak valid; tidak ada layer dibuat.")

    info = keterangan(meta, fitur, total_wilayah)
    atribusi = info["atribusi"]
    disclaimer = info["disclaimer"] or ""
    status_hitung = info["status_hitung"]
    abstrak = ("Sumber: HI Spatial Geo API, release {}.\nAtribusi: {}\nDisclaimer: {}"
               .format(info["release"],
                       " | ".join(atribusi) if atribusi else "-",
                       disclaimer))
    tulis_metadata_layer(
        memory, nama_layer, abstrak,
        [a for a in atribusi] + [disclaimer],
        ["HI Spatial", "batas wilayah", f"level {level_anak}", f"release {info['release']}"])

    # 5. Style otomatis
    print("\n[5] Style otomatis berdasarkan boundary_status")
    gaya_berdasarkan_status(memory)

    # 6. Basemap (di bawah layer)
    if TAMBAH_BASEMAP:
        print("\n[6] Tambah basemap OpenStreetMap")
        tambah_basemap(proj)

    # 7. GeoPackage + tabel informasi_sumber
    print("\n[7] Simpan ke GeoPackage")
    path = OUTPUT_GPKG or os.path.join(
        os.path.expanduser("~"), "qgis-sandbox",
        f"batas_{str(parent).replace('.', '_')}_L{level_anak}.gpkg")

    # Lepas dulu layer lama yang menunjuk berkas ini, supaya berkas bisa
    # diganti dengan aman (terutama di Windows yang mengunci berkas terbuka).
    for lama in list(proj.mapLayers().values()):
        sumber = (lama.source() or "").split("|", 1)[0]
        if lama.name() == nama_layer or (sumber and os.path.abspath(sumber) == os.path.abspath(path)):
            proj.removeMapLayer(lama.id())

    info_tabel = [
        ("release", info["release"]),
        ("base_url", BASE_URL),
        ("parent", parent),
        ("level_anak", level_anak),
        ("detail", DETAIL),
        ("jumlah_wilayah_regions", total_wilayah),
        ("jumlah_poligon", total_poligon),
        ("jumlah_tanpa_poligon", tanpa_poligon),
        ("status_final", status_hitung.get("final", 0)),
        ("status_indicative", status_hitung.get("indicative", 0)),
        ("waktu_ambil_utc", time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())),
        ("qgis_version", Qgis.QGIS_VERSION),
        ("disclaimer", disclaimer),
    ]
    for i, a in enumerate(atribusi, start=1):
        info_tabel.append((f"attribution_{i}", a))
    info_tabel.append(("catatan", "Polygon bersifat indikatif; bukan referensi hukum."))
    simpan_geopackage(memory, path, info_tabel)
    print(f"    {path} ({os.path.getsize(path)} byte)")

    # 8. Muat kembali dari GeoPackage
    print("\n[8] Muat kembali dari GeoPackage ke QGIS")
    layer = QgsVectorLayer(f"{path}|layername=batas_wilayah", nama_layer, "ogr")
    if not layer.isValid():
        raise SystemExit("Layer hasil GeoPackage tidak valid; periksa file.")
    gaya_berdasarkan_status(layer)
    try:
        if hasattr(layer, "saveStyleToDatabaseV2"):
            layer.saveStyleToDatabaseV2(
                "default", "warna berdasarkan boundary_status", True, "")
        else:
            layer.saveStyleToDatabase(
                "default", "warna berdasarkan boundary_status", True, "")
    except Exception as err:
        print(f"    (style tidak tersimpan di GeoPackage: {err})")
    proj.addMapLayer(layer)
    zoom_ke(layer, proj)

    # Ringkasan + kewajiban atribusi
    print("\n=== RINGKASAN ===")
    jumlah_fitur = memory.featureCount()
    print(f"Layer        : {nama_layer} "
          f"({jumlah_fitur} fitur, CRS {layer.crs().authid()})")
    print(f"GeoPackage   : {path}")
    print(f"Release      : {info['release']}")
    print("Status batas : " + ", ".join(f"{k}={v}" for k, v in status_hitung.items()))
    print(f"Tanpa polygon: {tanpa_poligon} wilayah (tidak ada fitur di layer ini)")
    print("\nAtribusi:")
    for a in atribusi:
        print(f"  - {a}")
    print(f"\nDisclaimer:\n  {disclaimer}")
    print("\nTabel 'informasi_sumber' di GeoPackage memuat atribusi, disclaimer, "
          "dan versi rilis.")
    return layer


def main():
    """Entri point Script Editor / Python Console QGIS."""
    try:
        if QgsApplication.instance() is None:
            raise ConfigError("Jalankan script ini dari QGIS Python Console, bukan terminal biasa.")
        _validasi_konfigurasi()
        jalankan(PARENT, LEVEL_ANAK)
    except ConfigError as err:
        print(f"\n[GAGAL] {err}")
        print("        Script berhenti tanpa mengubah project.")
    except ApiError as err:
        print("\n[GAGAL] " + _pesan_ramah(err.status, err.code, err.message))
        print("        Script berhenti tanpa mengubah project.")
    except SystemExit as err:
        print(f"\n[GAGAL] {err}")
    except Exception as err:
        print(f"\n[GAGAL] {type(err).__name__}: {err}")
        print("        Laporkan pesan di atas bila ini di luar dugaan.")


if __name__ in ("__main__", "__console__"):
    main()
