# Build the local Windows launcher without bundling configuration or reports.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$exe = Join-Path $root 'DataRefine.exe'
$source = Join-Path $PSScriptRoot 'DataRefine.cs'
& $compiler /nologo /target:winexe /optimize+ /reference:System.Windows.Forms.dll "/out:$exe" $source
if ($LASTEXITCODE -ne 0) { throw 'Launcher compilation failed.' }
Get-Item -LiteralPath $exe

