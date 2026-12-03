# Website page hand-off

The dashboard frontend is a single self-contained HTML file:

- `website/facebook-upload.html`

Its CSS and JavaScript are embedded in the HTML. Upload only this file to the root of the GitHub Pages website repository `jyotirlingshivmath/jyotirlingshivmath.github.io`. Keep the filename unchanged.

The intended page URL is:

`https://jyotirlingshivmath.in/facebook-upload.html`

Do not change the existing YouTube upload page or its files.

## Important: backend is not deployed yet

Before the page can log in, connect a Page token, or load Friday Releases, a separate HTTPS backend must be deployed and configured. In `facebook-upload.html`, replace:

`https://YOUR-BACKEND-DOMAIN`

with the real backend origin once it exists.

Do not put a GitHub token, Meta token, password, or other secret in this HTML file. The Facebook Page token is entered by the user in the dashboard and sent directly to the backend over HTTPS, where it is encrypted before storage.

The backend host must set `FRONTEND_ORIGIN=https://jyotirlingshivmath.in`, secure session settings, GitHub read-only access, and server-side secrets. It must also mount durable persistent storage at `DATA_DIR` and retain the same `FACEBOOK_TOKEN_ENCRYPTION_KEY` across deployments.

## Current feature status

The page currently supports dashboard login UI, Facebook Page token verification/save/disconnect through the backend, Friday Release/package discovery, individual Short ZIP import, video preview, and editable title/description saved to the review database. Import extracts only the metadata-declared video and optional SRT after validating paths and size limits.

Facebook Reels upload, scheduling, and publishing are not yet implemented. Import never publishes content.
