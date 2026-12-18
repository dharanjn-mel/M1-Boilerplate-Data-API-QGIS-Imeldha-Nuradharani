
import os
from qgis.core import QgsApplication, Qgis

QgsApplication.setPrefixPath(
    os.environ["QGIS_PREFIX_PATH"], True
)

app = QgsApplication([], False)
app.initQgis()

print("PyQGIS berhasil diinisialisasi!")
print("Versi QGIS:", Qgis.QGIS_VERSION)

app.exitQgis()