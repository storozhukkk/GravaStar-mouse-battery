param([string]$Python = "python", [string]$DistPath = "dist")
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Force build | Out-Null
    & $Python -c "from artwork import app_image; app_image().save('build/MouseBattery.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128)])"
    if ($LASTEXITCODE -ne 0) { throw "Icon build failed" }
    & $Python -m PyInstaller --noconfirm --onefile --windowed --noupx --name MouseBattery --distpath $DistPath --icon build/MouseBattery.ico --hidden-import pystray._win32 --collect-data sv_ttk --copy-metadata sv-ttk mouse_battery.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }
} finally {
    Pop-Location
}
