# Migration status

## Confirmed

- New private repository: `lettermanagementorthosgpgi-coder/jyotirling-creator-studio`.
- GitHub connection verified with read, write, and admin permissions.
- Existing repositories are left untouched.
- Existing project trees inspected: Live Scheduler, AI Channel Manager, SBV Creator, Shorts Review / Facebook Reels Dashboard, Facebook Pages Builder, and Scripture Storage.

## Copy policy

Copy application source, unit tests, safe example configuration, workflow definitions as inactive reference files, and the approved static master-thumbnail assets.

Do not copy:
- Scripture PDFs or large source-text archives; scripture passages are fetched directly from public online sources for the requested chapter/verse range.
- GitHub Actions secrets, OAuth/client secrets, access tokens, local credential files, or `.env` files containing live values.
- Production `progress.json`, upload queues, Facebook queues, or live broadcast state into active queues.
- Generated report databases, temporary media, old release packages, or obsolete thumbnails unless a specific migration need is established.

The old workflows that delete assets from a Release or publish to external platforms must not be activated unchanged. New-repository workflows will use local queues and new-repository credentials.

## Planned isolated modules

| Module | Source repository | Migration treatment |
|---|---|---|
| Live scheduler / YouTube | `jyotirlingshivmathlive` | Copy runtime code; replace sequential lesson selection with dashboard input in the new copy; keep old scheduler files untouched |
| Thumbnail creation | `jyotirling-ai-channel-manager` | Copy composer, master templates, dependencies, and tests; generate preview locally in this repository |
| SBV Shorts preparation | `jyotirling-sbv-creator` | Copy parser, AI provider adapter, tests, and validation; redesign release handoff so it cannot clear an existing external Release |
| Facebook Reels | `jyotirling-shorts-review-dashboard` | Copy worker/backend and UI source; create a clean approval queue |
| Facebook video pages | `jyotirling-shivmath-facebook` | Copy page builder and safe workflow source |
| Scripture text | Public online sources | Fetch only the selected verses/chapter at run time; do not copy or sync scripture PDFs |

## Scripture retrieval design

- Bhagavad Gita: fetch each requested verse individually from the existing VedicScriptures online API; validate returned chapter and verse numbers before generating SEO.
- Shiva Purana: fetch the online Sanskrit index, resolve the selected samhita/khand and chapter link, then verify that the page title and parent section match. Where available, fetch the English translation linked from that exact Sanskrit chapter for research context.
- The user supplies the selected khanda/samhita, numeric adhyaya, full chapter title, and a detailed prasang description (up to 8,000 characters) in the dashboard. The AI compares that description with the retrieved chapter; if the central episode does not match, it stops instead of producing SEO. Do not assume chapter numbers match across printed editions.
- The Shiva Purana source is the Wisdomlib digital Sanskrit/English index. The selected Sanskrit chapter page and its linked English chapter translation are retrieved at run time where available. The SEO prompt is instructed to write original Hindi content, not copy or closely translate the published translation. The exact Sanskrit page and linked translation URL are included in provenance.
- If a section/chapter cannot be resolved or the page does not match, the Live workflow stops rather than inventing events. An exact passage may be pasted into the dashboard as a manual source instead.

## Not yet production-ready

The modules must be wired together, secrets configured in the new repository, and non-publishing tests passed. Online source resolution and all chosen Shiva Purana section mappings require test validation. No external publishing workflow is enabled during migration.


## Implemented in the new repository

### Isolated code and assets

- Live Scheduler helpers, YouTube upload scheduler, Shorts renderer, requirements, approved Live master asset, and a clean Live progress file.
- AI Manager thumbnail composer, source modules, tests, both approved Gita/Shiv Puran master designs, and a new manual-preview entrypoint.
- SBV Creator parser/research code and tests.
- Facebook Reels scheduler, application/dashboard source and tests.
- Facebook video page builder and source workflow reference.
- Original source workflows are kept under each module's `reference-workflows/` folder. They are not active root workflows.
- Shiva Purana online lookup is chapter-scoped and edition-aware; no scripture PDFs are copied into Creator Studio.

### New root workflows

- `create-thumbnail.yml` — creates a preview with the copied AI Manager composer and the fixed master artwork.
- `schedule-custom-live.yml` — after explicit approval, accepts a custom topic and date/time, reuses existing SEO generation, creates the Broadcast, and uploads the approved PNG thumbnail. It does not use sequential lesson progression.
- `research-sbv.yml` — researches the SBV and adds/replaces only `shorts_manifest.json` in the selected Creator Studio Release. It does not clear other Release assets.
- `render-shorts.yml` — renders videos from source.mp4 + manifest and stores review packages in the same Release. It does not publish.
- `youtube-shorts-upload.yml` — processes the separate YouTube queue only after an item is explicitly added.
- `facebook-reels-scheduler.yml` — processes only approved pending Facebook items in the clean new queue.
- `build-facebook-pages.yml` — builds the Facebook video pages and sitemap inside this repository only.
- `modules/live_scheduler/scripture_web_sources.py` — retrieves the selected Shiv Purana Sanskrit chapter directly from the configured online source; Bhagavad Gita verses are fetched individually by the Live Scheduler from VedicScriptures.
- `test.yml` — isolated tests and Python/JavaScript syntax checks; it performs no external publishing.

### Dashboard

- `studio/dashboard.html` is a local browser dashboard. It holds the fine-grained GitHub token in page memory only; it does not save it in localStorage or cookies.
- `Open-Creator-Studio.bat` starts a local Python static server on Windows.
- The dashboard provides thumbnail preview, approval-gated Live scheduling, SBV research, Shorts rendering, Release review, individual video preview and separate YouTube/Facebook approvals.
- For scripture Live, the dashboard accepts the complete khanda/samhita and chapter details. If the online source is resolvable, the chapter source is fetched at run time.
- Each rendered Short has a separate metadata sidecar with source timecodes and subtitle cues. The dashboard extracts the MP4 from its ZIP package for actual review before enabling individual approval.
- Private repository Pages hosting is intentionally not enabled. The dashboard is intended to be served locally so the private control page is not made public.

## Test results

Latest code validation: GitHub Actions run `47064683515`, commit `296eb55154f75325d8acd1c33d3a4cb739cf504e` — all four jobs passed:
- Thumbnail Manager tests
- SBV Creator tests
- Facebook safety/storage tests
- Python syntax and dashboard JavaScript syntax checks

The latest changes were also checked after adding isolated queue merging and approval safeguards. Subsequent commits changed only documentation/README. Passing CI validates module tests and syntax; it does not replace live integration tests with newly configured YouTube/Meta credentials.

## Required new-repository secrets (not migrated automatically)

GitHub does not expose old Actions secret values for copying. Configure credentials directly in this repository only when ready:
- Live: `YOUTUBE_TOKEN_JSON`, `GEMINI_API_KEY`, and/or `OPENAI_API_KEY` as required.
- YouTube Shorts uploader: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`.
- Facebook: `FACEBOOK_PAGE_ACCESS_TOKEN`, `FACEBOOK_PAGE_ID`.
- SBV research: `OPENAI_API_KEY`; optional `OPENAI_MODEL` repository variable.

Do not put any secret in tracked files, Release assets, screenshots or chat.

## Not yet completed / production gate

- Online source retrieval has not yet completed end-to-end verification with live AI credentials. No scripture PDF sync or source-repository token is required.
- New-repository credentials have not been configured.
- No YouTube Live Broadcast, YouTube Short, or Facebook Reel has been created or published from this new repository.
- Full end-to-end tests with real credentials have not been run.
- Existing website deployment has deliberately not been changed. Facebook video pages generated here remain within Creator Studio until a separate website migration is authorized.
- Do not disable, archive, or modify any existing source repository. Keep using the old systems until the new repository passes real-world tests and is explicitly adopted by the user.
