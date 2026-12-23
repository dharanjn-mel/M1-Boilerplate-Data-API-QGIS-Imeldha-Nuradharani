"""Algoritma Processing: muat batas anak wilayah HI Spatial ke GeoPackage.

Pasang lewat Processing Toolbox > Python > "Add Script to Toolbox..." lalu pilih
file ini. Algoritma muncul di grup "HI Spatial".

Logika pengambilan data dipakai ulang dari ``muat_batas_wilayah.py`` (harus ada di
folder yang sama), sehingga perilaku (pagination, 413/429, atribut, tabel
informasi_sumber) identik dengan versi Script Editor.

Kredensial dibaca dari ``.env`` di folder proyek (``API_BASE_URL``, ``API_KEY``)
atau environment ``HI_SPATIAL_BASE_URL`` / ``HI_SPATIAL_API_KEY``.
"""

import importlib
import importlib.util
import os
import sys

from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFileDestination,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsVectorLayer,
)


def _kandidat_folder_core():
    """Lokasi-lokasi yang mungkin berisi modul inti muat_batas_wilayah.py."""
    kandidat = []

    def tambah(folder):
        if not folder:
            return
        folder = os.path.abspath(folder)
        if folder not in kandidat:
            kandidat.append(folder)

    env_dir = os.environ.get("HI_SPATIAL_SCRIPTS_DIR")
    if env_dir:
        tambah(env_dir)
    env_file = os.environ.get("HI_SPATIAL_ENV_FILE")
    if env_file:
        tambah(os.path.join(os.path.dirname(os.path.abspath(env_file)), "scripts"))

    try:
        from qgis.core import QgsProject
        home_qgis = QgsProject.instance().homePath()
        if home_qgis:
            tambah(os.path.join(home_qgis, "scripts"))
    except Exception:
        pass

    try:
        tambah(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        tambah(os.getcwd())
    tambah(os.path.join(os.getcwd(), "scripts"))

    home = os.path.expanduser("~")
    try:
        for nama in sorted(os.listdir(home)):
            if nama.startswith("M1_Boilerplate_Data_API_QGIS"):
                tambah(os.path.join(home, nama, "scripts"))
    except OSError:
        pass

    # Fallback path proyek (ubah bila folder proyek dipindah).
    tambah(r"C:\MAGANG HI SPATIAL\M1_Boilerplate_Data_API_QGIS - Copy\scripts")
    return kandidat


class MuatBatasWilayahProcessing(QgsProcessingAlgorithm):
    PARENT = "PARENT"
    LEVEL = "LEVEL"
    DETAIL = "DETAIL"
    LIMIT = "LIMIT"
    RELEASE = "RELEASE"
    OUTPUT = "OUTPUT"

    def name(self):
        return "muat_batas_wilayah_hispatial"

    def displayName(self):
        return "Muat batas wilayah (HI Spatial)"

    def group(self):
        return "HI Spatial"

    def groupId(self):
        return "hispatial"

    def shortHelpString(self):
        return (
            "Mengambil batas ANAK LANGSUNG wilayah dari HI Spatial Geo API "
            "(/regions + /boundaries, semua halaman) lalu menyimpannya sebagai "
            "GeoPackage berisi layer 'batas_wilayah' (EPSG:4326) dan tabel "
            "'informasi_sumber' (atribusi, disclaimer, release, jumlah fitur).\n\n"
            "Kredensial dibaca dari .env (API_BASE_URL, API_KEY) atau environment "
            "HI_SPATIAL_BASE_URL / HI_SPATIAL_API_KEY.\n\n"
            "Kuota: 30 request/menit, 5.000/bulan. Untuk level 4 (desa) satu "
            "provinsi dapat memerlukan puluhan menit."
        )

    def createInstance(self):
        return MuatBatasWilayahProcessing()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterString(
            self.PARENT, "Kode wilayah induk (mis. 11 = Aceh)", defaultValue="11"))
        self.addParameter(QgsProcessingParameterEnum(
            self.LEVEL, "Level anak langsung",
            options=["1 (provinsi)", "2 (kab/kota)", "3 (kecamatan)",
                     "4 (desa/kelurahan)"],
            defaultValue=1))
        self.addParameter(QgsProcessingParameterEnum(
            self.DETAIL, "Detail geometri",
            options=["simple (default)", "full"], defaultValue=0))
        self.addParameter(QgsProcessingParameterNumber(
            self.LIMIT, "Jumlah per halaman (maks 100)",
            type=QgsProcessingParameterNumber.Integer,
            minValue=10, maxValue=100, defaultValue=100))
        self.addParameter(QgsProcessingParameterString(
            self.RELEASE, "Pin rilis (kosong = terbaru)", defaultValue="",
            optional=True))
        self.addParameter(QgsProcessingParameterFileDestination(
            self.OUTPUT, "GeoPackage hasil",
            fileFilter="GeoPackage (*.gpkg)"))

    def _core(self):
        core = None
        # 1) Coba import biasa (bila modul inti sudah ada di sys.path).
        try:
            import muat_batas_wilayah as core
            core = importlib.reload(core)
        except ModuleNotFoundError:
            core = None
        # 2) Cari file inti di lokasi kandidat (folder proyek, home, fallback Windows).
        if core is None:
            for folder in _kandidat_folder_core():
                path = os.path.join(folder, "muat_batas_wilayah.py")
                if not os.path.isfile(path):
                    continue
                if folder not in sys.path:
                    sys.path.insert(0, folder)
                spec = importlib.util.spec_from_file_location(
                    "muat_batas_wilayah", path)
                modul = importlib.util.module_from_spec(spec)
                sys.modules["muat_batas_wilayah"] = modul
                spec.loader.exec_module(modul)
                core = modul
                break
        if core is None:
            raise QgsProcessingException(
                "Modul inti 'muat_batas_wilayah.py' tidak ditemukan. Simpan file "
                "itu di folder 'scripts' proyek (satu folder dengan script ini) "
                "atau set environment HI_SPATIAL_SCRIPTS_DIR. Folder diperiksa: "
                + "; ".join(_kandidat_folder_core()))
        # 3) Validasi konfigurasi (ConfigError dari script inti -> pesan Processing).
        try:
            core._validasi_konfigurasi()
        except core.ConfigError as err:
            raise QgsProcessingException(f"Konfigurasi API belum lengkap: {err}")
        return core

    def processAlgorithm(self, parameters, context, feedback):
        core = self._core()

        parent = self.parameterAsString(parameters, self.PARENT, context).strip()
        if not parent:
            raise QgsProcessingException("Kode wilayah induk (PARENT) wajib diisi.")
        level = self.parameterAsEnum(parameters, self.LEVEL, context) + 1
        detail = ["simple", "full"][self.parameterAsEnum(
            parameters, self.DETAIL, context)]
        limit = self.parameterAsInt(parameters, self.LIMIT, context)
        release = self.parameterAsString(parameters, self.RELEASE, context).strip()
        out = self.parameterAsFileOutput(parameters, self.OUTPUT, context)
        if not out.lower().endswith(".gpkg"):
            out += ".gpkg"

        core.DETAIL = detail
        core.LIMIT = limit
        core.PIN_RELEASE = release
        core.OUTPUT_GPKG = out

        feedback.pushInfo(
            f"parent={parent!r}, level={level}, detail={detail}, "
            f"limit={limit}, release={release or '(terbaru)'}")

        feedback.pushInfo("1) Ambil daftar wilayah (/regions) ...")
        try:
            wilayah, pag_regions, meta_regions = core.ambil_semua_halaman(
                "/regions", {"parent": parent, "level": level, "release": release})
        except core.ApiError as err:
            raise QgsProcessingException(
                core._pesan_ramah(err.status, err.code, err.message))
        total_wilayah = pag_regions.get("total", len(wilayah))
        if total_wilayah == 0:
            raise QgsProcessingException(
                f"Tidak ada wilayah dengan parent={parent!r} level={level!r}. "
                f"parent hanya menyaring anak langsung; periksa "
                f"/regions/{parent}/children atau /search?q=...")

        feedback.pushInfo("2) Ambil batas semua halaman (/boundaries) ...")
        try:
            fitur, pag_boundaries, meta = core.ambil_semua_halaman(
                "/boundaries",
                {"parent": parent, "level": level, "detail": detail,
                 "release": release})
        except core.ApiError as err:
            raise QgsProcessingException(
                core._pesan_ramah(err.status, err.code, err.message))
        if not fitur:
            raise QgsProcessingException(
                "Tidak ada polygon dari /boundaries untuk filter ini.")

        total_poligon = pag_boundaries.get("total", len(fitur))
        tanpa_poligon = pag_boundaries.get("without_boundary", 0)
        feedback.pushInfo(
            f"3) Kelengkapan: /boundaries total={total_poligon} + "
            f"without_boundary={tanpa_poligon} = "
            f"{total_poligon + tanpa_poligon}; /regions total={total_wilayah}")
        if total_poligon + tanpa_poligon != total_wilayah:
            feedback.pushWarning(
                "Angka tidak cocok; periksa filter parent/level/release.")
        if not meta.get("release"):
            meta["release"] = meta_regions.get("release")
        if not meta.get("attribution"):
            meta["attribution"] = meta_regions.get("attribution") or []
        if not meta.get("disclaimer"):
            meta["disclaimer"] = meta_regions.get("disclaimer")

        feedback.setProgress(60)
        nama = f"Batas {parent} level {level}"
        memory = core.buat_layer_batas(fitur, nama)
        if memory.featureCount() == 0:
            raise QgsProcessingException(
                "Semua geometri kosong/tidak valid; tidak ada layer dibuat.")
        core.gaya_berdasarkan_status(memory)

        info = core.keterangan(meta, fitur, total_wilayah)
        atribusi = info["atribusi"]
        disclaimer = info["disclaimer"] or ""
        status = info["status_hitung"]
        abstrak = ("Sumber: HI Spatial Geo API, release {}. Atribusi: {}. "
                   "Disclaimer: {}".format(
                       info["release"], " | ".join(atribusi) or "-", disclaimer))
        core.tulis_metadata_layer(
            memory, nama, abstrak, list(atribusi) + [disclaimer],
            ["HI Spatial", "batas wilayah", f"level {level}",
             f"release {info['release']}"])

        info_tabel = [
            ("release", info["release"]),
            ("base_url", core.BASE_URL),
            ("parent", parent),
            ("level_anak", level),
            ("detail", detail),
            ("jumlah_wilayah_regions", total_wilayah),
            ("jumlah_poligon", total_poligon),
            ("jumlah_tanpa_poligon", tanpa_poligon),
            ("status_final", status.get("final", 0)),
            ("status_indicative", status.get("indicative", 0)),
            ("disclaimer", disclaimer),
        ]
        for i, a in enumerate(atribusi, start=1):
            info_tabel.append((f"attribution_{i}", a))
        info_tabel.append(
            ("catatan", "Polygon bersifat indikatif; bukan referensi hukum."))

        feedback.pushInfo(f"4) Tulis GeoPackage: {out}")
        core.simpan_geopackage(memory, out, info_tabel)

        # Simpan style categorized ke dalam GeoPackage (tabel layer_styles).
        try:
            dari_gpkg = QgsVectorLayer(
                f"{out}|layername=batas_wilayah", nama, "ogr")
            if dari_gpkg.isValid():
                core.gaya_berdasarkan_status(dari_gpkg)
                dari_gpkg.saveStyleToDatabaseV2(
                    "default", "warna berdasarkan boundary_status", True, "")
        except Exception as err:
            feedback.pushWarning(f"Style tidak tersimpan di GeoPackage: {err}")

        feedback.setProgress(100)

        feedback.pushInfo(f"Jumlah fitur: {memory.featureCount()} (CRS EPSG:4326)")
        feedback.pushInfo(f"Release: {info['release']}")
        feedback.pushInfo(
            "Status batas: " + ", ".join(f"{k}={v}" for k, v in status.items()))
        for a in atribusi:
            feedback.pushInfo(f"Atribusi: {a}")
        feedback.pushInfo(f"Disclaimer: {disclaimer}")
        return {self.OUTPUT: out}
