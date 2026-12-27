# Associate the local desktop build with this trusted checkout. Never copy its .env.
$ErrorActionPreference = 'Stop'
$project = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$homeDir = Join-Path $env:LOCALAPPDATA 'DataRefine\LocalBuild'
foreach ($dir in @((Join-Path $env:LOCALAPPDATA 'DataRefine'), $homeDir)) {
    if ((Test-Path -LiteralPath $dir) -and ((Get-Item -LiteralPath $dir -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Unexpected settings directory link.'
    }
}
[IO.Directory]::CreateDirectory($homeDir) | Out-Null
$file = Join-Path $homeDir 'workspace.txt'
if (Test-Path -LiteralPath $file) {
    if (((Get-Item -LiteralPath $file -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        [IO.File]::ReadAllText($file).Trim() -ne $project) {
        throw 'Existing workspace association preserved. Review workspace.txt first.'
    }
} else {
    $stream = [IO.File]::Open($file, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes($project)
        $stream.Write($bytes, 0, $bytes.Length)
    } finally {
        $stream.Dispose()
    }
}
