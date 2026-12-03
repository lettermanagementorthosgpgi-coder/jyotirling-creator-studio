# Multi-Platform Publishing Dashboard

## Product direction

Build one independent publishing dashboard with a shared media/review workflow and isolated platform adapters. Facebook is the first working integration. YouTube, Rumble, and future platforms appear as planned destinations but remain disconnected until their own integration is implemented and tested.

## Safety and repository boundaries

- Work only in this repository: `lettermanagementorthosgpgi-coder/jyotirling-shorts-review-dashboard`.
- Do not modify the existing YouTube uploader, Shorts Creator, or Live Scheduler repositories, workflows, OAuth settings, or credentials.
- Do not publish automatically. Every publish action must require an explicit user action and a clear final confirmation.
- Never put access tokens, app secrets, passwords, or private keys in browser code, Git history, logs, or uploaded artifacts.
- Keep platform credentials server-side. Browser code must call this dashboard's authenticated backend.
- Keep each platform adapter isolated so a failure or change in one platform cannot affect another.

## Initial platform navigation

- Facebook: first integration; Page publishing and Reels workflow.
- YouTube: planned; connect later as a separate adapter.
- Rumble: planned; confirm supported upload/API workflow before implementation.
- Other platforms: add only after confirming their official publishing method and permissions.

## Friday Release ingestion (required first-class workflow)

- Source repository: `lettermanagementorthosgpgi-coder/jyotirlingshivmathlive`.
- Source: GitHub Release tag `Friday` (discover releases dynamically, with `Friday` selected by default).
- Match the existing YouTube planner's package convention: list every asset matching `short_<number>_package.zip` (not only a hard-coded 10), and sort numerically.
- Current inspected Friday Release (2026-11-28) contains `short_01_package.zip` through `short_10_package.zip`, plus `shorts_manifest.json`, `source.mp4`, and `youtube_shorts_package.zip`.
- Import/show the individual `short_<number>_package.zip` entries as the schedulable Shorts. Do not list `source.mp4` or the aggregate `youtube_shorts_package.zip` as individual Shorts.
- Read the ZIP metadata/manifest to populate the correct video preview, title, description, hashtags, tags, and other supported fields. Do not guess metadata; show unavailable fields as unavailable.
- The dashboard must discover all matching packages in the selected release automatically, including future releases with more or fewer Shorts. Refreshing the release list must not duplicate already imported items.
- Keep the source uploader and its GitHub token out of browser code. Use a secure server-side GitHub connection with read-only access to the source repository; do not request the user's PAT in the dashboard.
- The existing YouTube upload planner/repository is reference-only. Do not edit it or its workflows.

## Facebook-first implementation sequence

1. Build the platform selector and Facebook publishing workspace.
2. Implement secure server-side discovery of the Friday Release and all individual Short ZIP packages as specified above.
3. Import and persist package media/metadata so it remains available after the GitHub Release retention/asset changes; show a preview and editable Facebook caption/title.
4. Add secure server-side configuration for the Meta app and Page authorization. Do not accept tokens pasted into the UI.
5. Implement the Facebook Reels upload lifecycle on the server, including resumable/binary transfer where required.
6. Show upload progress and the resulting Facebook media ID/status.
7. Add per-video date/time selection and a durable schedule queue. Verify the current Meta API's supported scheduling method; if native future scheduling is unavailable for Reels, upload/prepare the media and use a reliable server-side publish worker at the chosen time. Never claim scheduled until this is implemented and tested.
8. Keep the final scheduling/publish action behind explicit confirmation; do not publish during import or preview.
9. Test with a clearly confirmed test publication before enabling normal scheduling.

## Shared workflow planned for all platforms

- Select one or more destinations.
- Review the media and platform-specific title/caption/description/tags.
- Validate file type, size, duration, and required fields per destination.
- Show a per-platform readiness state.
- Require explicit approval before publishing.
- Track each destination independently: queued, uploading, published, failed, or needs attention.
- Store platform post IDs and public URLs when returned.

## Architecture

- **Single-file desktop page:** deliver the user-facing uploader as one self-contained `facebook-upload.html`, with CSS and JavaScript embedded. The page must work when copied alone to the user's GitHub Pages website; do not require separate CSS/JS files.
- Keep internal backend modules, platform adapters, queue workers, and storage separate on the server. A single HTML frontend does not mean one-file backend architecture.
- Shared dashboard UI: media selection, preview, metadata editor, approval, schedule, and history.
- Platform adapter interface: validation, authorization status, upload, publish/finalize, and status lookup. Each platform gets its own credential record and adapter; future multi-platform selection and per-platform scheduling must not mix tokens or queues.
- Facebook adapter first; future adapters must not share or reuse another platform's credentials.
- Server-side job/queue layer for long-running uploads and retries.
- Persistent database/storage for media metadata, approval records, upload state, and audit history.
- HTTPS and authenticated dashboard access are required before production use.

## Current status

- Facebook-first UI and GitHub Pages hand-off bundle are prepared.
- Backend can list Releases and individual Short ZIP assets.
- An authenticated ZIP inspection endpoint downloads a selected package server-side and returns file inventory plus metadata JSON shape. It does not extract, persist, preview, or publish files.
- Single-file HTML now includes Facebook Page token connection UI, server-side Meta token verification, encrypted-at-rest storage, connection status, and disconnect endpoints. This requires a persistent `FACEBOOK_TOKEN_ENCRYPTION_KEY` secret and persistent backend storage; no actual Page token has been entered or stored yet.
- ZIP import, metadata mapping, video preview, Facebook Reels upload, durable scheduling, and production hosting remain unimplemented. The Facebook connection flow is code-complete but cannot be used until the backend is hosted and configured.
- The dashboard is not yet a working uploader. Facebook API upload and production hosting must not be described as operational until implemented and tested end-to-end.

## Website deployment decision (confirmed by user)

- The public dashboard entry page will be hosted on the user's existing GitHub Pages website: `jyotirlingshivmath.in`, as a standalone page alongside the existing YouTube HTML upload page.
- Proposed page path: `facebook-upload.html` (final URL: `https://jyotirlingshivmath.in/facebook-upload.html`, subject to the site's existing custom-domain routing).
- GitHub Pages is static hosting only. It will serve the HTML/CSS/JavaScript frontend; it must not contain GitHub PATs, Meta Page tokens, app secrets, or database credentials.
- The authenticated backend/API, persistent queue/database, media storage, and scheduled publishing worker must run on a separate HTTPS-capable backend host. The website page will call that backend using an explicitly configured API base URL and secure session/authentication.
- Configure CORS to allow only the user's website origin. Use secure, HttpOnly, SameSite cookies or another reviewed session mechanism; do not place long-lived secrets in localStorage or URL parameters.
- Do not alter the existing YouTube HTML page or its upload workflow.
- The website repository is `jyotirlingshivmath/jyotirlingshivmath.github.io` (public, default branch `main`). Current GitHub connection has read-only access to that repository, so the new page must not be committed there until write access is explicitly granted or the user chooses to add the prepared HTML page themselves.
