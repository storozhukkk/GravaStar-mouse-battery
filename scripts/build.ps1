param([string]$Python = "python", [string]$DistPath = "dist")
$ErrorActionPreference = "Stop"
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    New-Item -ItemType Directory -Force build | Out-Null
    & $Python -c "from mousebattery.artwork import app_image; app_image().save('build/MouseBattery.ico',sizes=[(16,16),(32,32),(48,48),(64,64),(128,128)])"
    if ($LASTEXITCODE -ne 0) { throw "Icon build failed" }
    $icon = (Resolve-Path build/MouseBattery.ico).Path
    $notices = (Resolve-Path docs/THIRD-PARTY-NOTICES.txt).Path
    & $Python -m PyInstaller --noconfirm --onefile --windowed --noupx --name MouseBattery `
        --specpath build --distpath $DistPath --icon $icon --add-data "${notices}:docs" `
        --hidden-import pystray._win32 --collect-data sv_ttk --copy-metadata sv-ttk mouse_battery.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }
} finally {
    Pop-Location
}
