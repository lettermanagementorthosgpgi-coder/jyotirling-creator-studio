# Architecture and operating notes

Phone camera and microphone
    -> RTMP over home Wi-Fi
    -> Windows 11 PC: MediaMTX on port 1935, path /phone
    -> FFmpeg reads the local stream
    -> YouTube, Facebook, Rumble and optional extra destination

## Upload bandwidth
The phone-to-PC stream stays on the home LAN. The PC uploads one copy per destination. Estimate required sustained upload as encoder bitrate multiplied by the number of destinations, then add 25-30% headroom. Measure the actual home upload speed before choosing a bitrate.

## Run order
1. Start MediaMTX on the PC.
2. Connect the phone app to rtmp://PC-LAN-IP:1935/phone.
3. Start publishing from the phone.
4. Start FFmpeg relay on the PC.
5. Confirm every platform receives a healthy stream before making it public.

## Troubleshooting
- Phone cannot connect: check same Wi-Fi, PC Wi-Fi IPv4 address, and Windows Private-network firewall permission.
- FFmpeg connection refused: MediaMTX is not running or the input path is wrong.
- One platform fails: check its full RTMP URL and account/live permissions. Keep its key private.
- No audio: verify the phone app is sending an audio track.
- Stuttering: reduce phone bitrate/resolution or destinations; check sustained upload.

No router port forwarding is required for this LAN-only ingest design.
