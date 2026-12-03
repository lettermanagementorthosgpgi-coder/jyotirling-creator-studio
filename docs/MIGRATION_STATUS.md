# Migration status

## Confirmed

- New private repository: `lettermanagementorthosgpgi-coder/jyotirling-creator-studio`.
- GitHub connection verified with read, write, and admin permissions.
- Existing repositories are left untouched.
- Existing project trees inspected: Live Scheduler, AI Channel Manager, SBV Creator, Shorts Review / Facebook Reels Dashboard, Facebook Pages Builder, and Scripture Storage.

## Copy policy

Copy application source, unit tests, safe example configuration, workflow definitions as inactive reference files, and the approved static master-thumbnail assets.

Do not copy:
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
| Scripture PDFs | `jyotirling-scripture-storage` | Copy the two required primary-source PDFs into `scripture_sources/pdfs/` |

## Not yet production-ready

The modules must be wired together, secrets configured in the new repository, and non-publishing tests passed. Dashboard hosting and the safest authenticated GitHub Actions dispatch mechanism also need to be validated. No external publishing workflow is enabled during migration.
