$ErrorActionPreference='Stop'
if (!$env:HPEESOF_DIR) { $env:HPEESOF_DIR='C:\Program Files\Keysight\ADS2027' }
$work=Join-Path (Split-Path $PSScriptRoot) 'local'
New-Item -ItemType Directory -Force $work | Out-Null
Push-Location $work
try {
    foreach ($name in 'LPF100','microstrip','FMC_pair') {
        & "$env:HPEESOF_DIR\bin\hpeesofsim.exe" -r $name "..\sim\$name.ads"
        if ($LASTEXITCODE -ne 0) {throw "ADS failed on $name"}
    }
    python ..\sim\ads_read.py
    if ($LASTEXITCODE -ne 0) {throw "LPF100 data read failed"}
    python ..\sim\pair.py
    if ($LASTEXITCODE -ne 0) {throw "FMC_pair data read failed"}
} finally {Pop-Location}
