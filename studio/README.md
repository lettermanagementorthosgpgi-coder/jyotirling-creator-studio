# Local Creator Studio Dashboard

## Start on Windows

1. Download/clone this private repository to your Windows computer.
2. Make sure Python 3 is installed.
3. Double-click `Open-Creator-Studio.bat`.
4. The browser opens at `http://127.0.0.1:8765/studio/dashboard.html`.
5. The command window must remain open while using the dashboard. Close it or press Ctrl+C to stop the local server.

The dashboard is a static local page. GitHub API calls go directly from your browser to this private repository. The fine-grained GitHub token is held only in the page's JavaScript memory and is cleared when the page is closed or the Clear token button is used. It is not written to localStorage, cookies, or repository files.

## Fine-grained PAT permissions

Create a fine-grained token restricted to only this repository:
`lettermanagementorthosgpgi-coder/jyotirling-creator-studio`

Grant:
- Contents: Read and write
- Actions: Read and write
- Metadata: Read-only (normally mandatory)

Enter it into the dashboard connection field. Never put it into this repository, a chat, or a shared screenshot.

## Dashboard flow

- Fill the Live topic, thumbnail subject, programme and schedule. For Bhagavad Gita, either paste the complete lesson or enter a reference such as “अध्याय 4 श्लोक 15”; the workflow fetches the selected Sanskrit verses and Hindi reference meanings from the verified online verse source. Shiv Puran still requires the complete lesson text.
- Generate the Thumbnail Preview.
- Inspect the actual 1280×720 image.
- Check the approval box and dispatch the Live workflow only when satisfied.
- For Shorts, create a Release in this repository, upload one SBV, run SBV research, upload source.mp4 to the same Release, then render Shorts.
- Load the Release's metadata sidecars; separately approve each Short for YouTube or Facebook and set its schedule.

## Current setup prerequisites

Add these Actions Secrets in this repository before using the respective workflow:

### YouTube Live
- `YOUTUBE_TOKEN_JSON`: serialized OAuth authorized-user JSON accepted by Google Credentials, with YouTube Live write permissions.
- `GEMINI_API_KEY`: if the configured metadata generator uses Gemini.
- `OPENAI_API_KEY`: fallback or other configured AI stages as applicable.

### YouTube Shorts publishing
- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN` (YouTube upload scope)

### Facebook Reels
- `FACEBOOK_PAGE_ACCESS_TOKEN`
- `FACEBOOK_PAGE_ID`

### Scripture PDF sync
- `SOURCE_MATERIALS_READ_TOKEN`: fine-grained Contents: Read-only token for the two private source repositories `jyotirling-scripture-storage` and `jyotirlingshivmathlive`.

### Shorts research
- `OPENAI_API_KEY`
- optional repository variable `OPENAI_MODEL`

Do not copy API keys, OAuth tokens, or live credentials from old repositories into files. Re-add them as secrets directly in the new repository.

## Safety

- Existing repositories remain unchanged.
- New queues and Live progress are clean and separate.
- Every Live Broadcast requires the user approval input.
- Every Short must be individually added to an upload queue.
- The SBV workflow replaces only the manifest asset in the selected Release; it does not delete source.mp4 or unrelated assets.
- The rendering workflow does not publish Shorts.
- The dashboard does not store the PAT.
