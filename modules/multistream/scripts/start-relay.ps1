$ErrorActionPreference = "Stop"
$repoRoot = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $repoRoot ".env"
if (-not (Test-Path $envFile)) { throw "Local .env not found. Copy .env.example to .env and add platform URLs privately." }

Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()
    if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
        $parts = $line -split "=", 2
        [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
    }
}
$inputUrl = $env:LOCAL_INPUT_URL
if (-not $inputUrl) { $inputUrl = "rtmp://127.0.0.1:1935/phone" }
$ffmpeg = $env:FFMPEG_PATH
if (-not $ffmpeg) { $ffmpeg = "ffmpeg" }
if ($ffmpeg -ne "ffmpeg" -and -not (Test-Path $ffmpeg)) { throw "FFmpeg not found at $ffmpeg. Correct FFMPEG_PATH in local .env." }

$destinations = @($env:YOUTUBE_RTMP_URL, $env:FACEBOOK_RTMP_URL, $env:RUMBLE_RTMP_URL, $env:EXTRA_RTMP_URL) | Where-Object { $_ -and $_.Trim() }
if ($destinations.Count -eq 0) { throw "No destinations configured. Add at least one complete RTMP URL to local .env." }

# FFmpeg tee muxer fans out one encoded input to all configured destinations.
# Escape tee delimiters in URLs before joining the output list.
$bs = [string][char]92
$teeTargets = ($destinations | ForEach-Object {
    $url = $_.Replace("|", ($bs + "|"))
    "[f=flv:onfail=ignore]$url"
}) -join "|"

Write-Host "Input: $inputUrl"
Write-Host "Configured destinations: $($destinations.Count)"
Write-Host "Starting relay. Press Ctrl+C to stop."
& $ffmpeg -hide_banner -loglevel info -rw_timeout 15000000 -i $inputUrl -map 0:v:0 -map "0:a?" -c copy -f tee $teeTargets
if ($LASTEXITCODE -ne 0) { throw "FFmpeg exited with code $LASTEXITCODE. Check stream input and destination URLs." }
