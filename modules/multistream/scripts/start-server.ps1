$ErrorActionPreference = "Stop"
$serverDir = "C:\JyotirlingStream\MediaMTX"
$exe = Join-Path $serverDir "mediamtx.exe"
$config = Join-Path $PSScriptRoot "..\mediamtx.yml"
if (-not (Test-Path $exe)) { throw "mediamtx.exe not found at $exe. Download and extract the Windows amd64 release." }
if (-not (Test-Path $config)) { throw "mediamtx.yml not found at $config." }
Write-Host "Starting local RTMP ingest server..."
Write-Host "Phone publish URL: rtmp://PC-LAN-IP:1935/phone"
Write-Host "Keep this window open during the live. Press Ctrl+C to stop."
& $exe $config
