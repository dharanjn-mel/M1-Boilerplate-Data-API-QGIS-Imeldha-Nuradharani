param(
    [Parameter(Mandatory = $true)]
    [string]$Script
)

$base = "C:\Program Files\QGIS 3.44.9"

$env:PYTHONHOME = "$base\apps\Python312"
$env:QGIS_PREFIX_PATH = "$base\apps\qgis-ltr"

$env:PYTHONPATH = "$base\apps\qgis-ltr\python;$base\apps\qgis-ltr\python\plugins"

$env:PROJ_LIB = "$base\share\proj"
$env:GDAL_DATA = "$base\apps\gdal\share\gdal"

$env:PATH = "$base\apps\qgis-ltr\bin;$base\apps\Qt5\bin;$base\apps\Python312;$base\apps\gdal\bin;$base\bin;" + $env:PATH

$env:QT_QPA_PLATFORM_PLUGIN_PATH = "$base\apps\Qt5\plugins"

$Python = "$base\apps\Python312\python.exe"

& $Python $Script
