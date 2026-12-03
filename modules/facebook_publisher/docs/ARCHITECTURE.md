# Architecture

## Independent components

### Creator input
Read-only integration with `lettermanagementorthosgpgi-coder/jyotirling-youtube-shorts`. The Creator workflow is manually started and produces the `jyotirling-shorts-review` Actions artifact. The documented ZIP contains MP4 clips, SRT captions, and `shorts_metadata.json`. Artifacts expire after 7 days.

### Dashboard application
- Browser: displays imported videos, captions and metadata; sends user decisions to the server.
- API server: authenticates the user, reads Creator artifacts using a narrowly scoped GitHub token, validates ZIP members, stores review assets and decisions.
- Durable storage: must persist imported MP4/SRT/JSON, approval state and scheduled jobs across restarts.
- Scheduler worker: processes only explicitly approved jobs; uploads via this project's own YouTube OAuth credentials.

## Security rules
- GitHub PAT, YouTube client secret, refresh token, and dashboard password hash stay server-side.
- Never put credentials in HTML, JavaScript, query strings, localStorage, or Git history.
- Require HTTPS and authenticated sessions for every API route.
- Use CSRF protection for state-changing browser requests.
- Reject ZIP path traversal, oversized files, unexpected file types and malformed metadata.
- No automatic publishing on import. New items always start as `pending_review`.
- Reject and approval decisions are recorded with timestamps.
- Scheduled worker claims jobs atomically to avoid duplicate uploads.
- Do not log access tokens, passwords, refresh tokens or uploaded video bytes.

## Hosting
This repository is the source code only. A production host must run the API and scheduler with persistent disk/database and HTTPS. Static GitHub Pages cannot run this backend and cannot privately publish a site from this Free-plan private repository.
