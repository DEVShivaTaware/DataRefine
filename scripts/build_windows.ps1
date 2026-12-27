param([switch]$UseCheckout, [switch]$ReplaceBuild)
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $project '.venv\Scripts\python.exe'
Push-Location $project
try {
    & $python -c "import platform,sys; sys.exit(0 if platform.machine()=='AMD64' and sys.maxsize>2**32 else 1)"
    if ($LASTEXITCODE) { throw 'Use a Windows x64 Python environment.' }
    $arguments = @('-m', 'PyInstaller')
    if ($ReplaceBuild) {
        foreach ($path in @('dist','dist\DataRefine','build','build\DataRefine')) {
            if ((Test-Path $path) -and ((Get-Item -LiteralPath $path -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw 'Build directories must not be links.'
            }
        }
        $arguments += '--noconfirm'
    }
    & $python @arguments 'windows\DataRefine.spec'
    if ($LASTEXITCODE) { throw 'PyInstaller build failed.' }
    & $python 'windows/check_bundle.py'
    if ($LASTEXITCODE) { throw 'Bundle verification failed.' }
    if ($UseCheckout) { & (Join-Path $PSScriptRoot 'connect_windows.ps1') }
    Get-Item -LiteralPath 'dist\DataRefine\DataRefine.exe'
} finally {
    Pop-Location
}
