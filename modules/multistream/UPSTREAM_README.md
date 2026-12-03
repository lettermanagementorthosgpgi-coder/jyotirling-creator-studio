# Jyotirling Multistream Server

A self-hosted, Windows 11 based relay: Android phone camera app -> local Wi-Fi -> MediaMTX -> FFmpeg -> YouTube / Facebook / Rumble.

**No streaming keys, tokens, passwords, or private URLs belong in this repository.** Keep real destination URLs and stream keys only in a local `.env` file (ignored by Git).

## Current design

- Phone 3a sends one RTMP feed over the home Wi-Fi to the Windows PC.
- MediaMTX receives that feed at `rtmp://PC-LAN-IP:1935/phone`.
- FFmpeg reads `rtmp://127.0.0.1:1935/phone` and relays the same encoded audio/video to each configured destination.
- The PC remains powered on and connected for the entire live session.

The phone-to-PC leg is local network traffic. The PC's internet upload must carry one outgoing copy per platform. For example, three destinations at 2.5 Mbps each need roughly 7.5 Mbps upload plus headroom.

## Windows setup (preferred: native executables)

1. Download the Windows amd64 standalone MediaMTX release from https://github.com/bluenviron/mediamtx/releases and extract it into a folder, for example `C:\\JyotirlingStream\\MediaMTX`.
2. Copy this repository's `mediamtx.yml` into that folder, beside `mediamtx.exe`.
3. Download a trusted Windows FFmpeg build from https://ffmpeg.org/download.html and place `ffmpeg.exe` in `C:\\JyotirlingStream\\bin` (or add its folder to PATH).
4. Copy `.env.example` to `.env` in the repository folder. Edit it locally and enter the complete RTMP publish URL for each platform. Never commit `.env`.
5. Run `scripts\\start-server.ps1` in PowerShell. Allow MediaMTX through Windows Firewall on **Private networks only** when prompted.
6. Install a compatible RTMP camera app on the phone. Set its server/publish URL to `rtmp://PC-LAN-IP:1935/phone`. Keep the phone and PC on the same trusted home Wi-Fi.
7. Start the phone stream, then run `scripts\\start-relay.ps1`. Stop the relay with Ctrl+C.

Find the PC's LAN IPv4 address with `ipconfig` (Wi-Fi adapter). It commonly looks like `192.168.x.x`; use the actual address shown on your PC.

## Optional Docker Compose

`docker-compose.yml` is provided for users who already have Docker Desktop. On Windows, native MediaMTX is the simpler first setup. Do not run both server methods on the same ports simultaneously.

## Safety

- Do not configure router port forwarding for RTMP (port 1935).
- Allow MediaMTX through Windows Firewall only on Private networks.
- Do not paste platform stream keys into chat, issues, screenshots, or GitHub.
- This repository is currently public. It contains configuration templates only; keep it that way until all private values are safely stored locally.
- Test first with private/unlisted destinations. Do not replace the existing manual YouTube/Facebook live workflow until the new path has been tested end-to-end.

## Important limitations

- This is a relay, not a cloud service. The home PC must stay on for the whole broadcast.
- Each additional destination increases required outbound internet upload.
- Platform ingest availability, account permissions, bitrate limits, and stream-key settings are controlled by each platform.
- The selected Android RTMP camera app still needs a separate check for watermark, session-duration and background-operation limits before relying on it.

## Files

- `mediamtx.yml`: local RTMP ingest configuration.
- `docker-compose.yml`: optional MediaMTX container.
- `scripts/start-server.ps1`: launches native MediaMTX.
- `scripts/start-relay.ps1`: sends the incoming stream to configured destinations.
- `.env.example`: safe template; replace values only in a local ignored `.env`.
