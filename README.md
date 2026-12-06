# Jyotirling Creator Studio

A new, private, independent control centre for Jyotirling Shivmath's YouTube Live, thumbnail creation, Shorts preparation, and Facebook publishing workflows.

## Safety boundary

- This repository is the new workspace. Existing repositories remain unchanged and continue to operate independently.
- Source code and approved static assets will be copied into this repository before integrations are rewritten for local operation.
- No production workflow is enabled until its new-repository version is reviewed and tested.
- Secrets, OAuth refresh tokens, Page access tokens, personal access tokens, and local credential files must only be configured in this repository's GitHub Actions Secrets / Variables. They must never be committed.
- Existing production queues, YouTube broadcast IDs, upload histories, and progression state are not copied into active queues. A clean state prevents accidental duplicate publishing.
- No live broadcast, video upload, Facebook publication, or destructive Release cleanup is triggered by setup or tests.

## Intended layout

- `studio/` — new dashboard and orchestration layer.
- `modules/live_scheduler/` — isolated copy of the existing Live Scheduler and its runtime dependencies.
- `modules/thumbnail_manager/` — isolated copy of the existing AI Manager thumbnail composer, master templates, and tests.
- `modules/sbv_creator/` — isolated SBV parsing and Shorts-manifest generation code.
- `modules/facebook_publisher/` — isolated Facebook Reels worker and dashboard backend.
- `modules/facebook_pages/` — Facebook video page/sitemap builder.
- The dashboard accepts the full lesson text pasted by the user; AI creates SEO from that text and the supplied hook.
- `docs/` — migration, setup, and validation notes.

## Operating principles

1. The dashboard is the only new control point; processing modules run from this repository.
2. The daily Live form accepts programme, topic/chapter details, Tiny Title, date, and local time (Asia/Kolkata). It does not require the old sequential lesson selector.
3. The existing AI Manager thumbnail composer and its approved master designs are reused; the Live workflow consumes the resulting approved image.
4. Paste the complete lesson (up to 20,000 characters), or provide a concise scripture reference. For Bhagavad Gita, chapter and verse numbers retrieve the exact verses; for Shiva Purana, a concise episode reference is checked against the user-entered samhita/khanda/chapter. The user's chapter reference is preserved exactly. A pasted full lesson remains the primary source. No scripture PDF sync is used.
5. Each Short requires individual human approval before publication.
6. Facebook Reels are processed only when an item is explicitly approved.
7. Every workflow is idempotent where possible and records status/error details.
8. Any destructive action is disabled by default and requires a separate explicit confirmation.

## Migration status

See [docs/MIGRATION_STATUS.md](docs/MIGRATION_STATUS.md). The repository is being assembled in isolated copies. It is not yet the active production system. Do not disable or change any existing repository until the new system passes end-to-end tests and is explicitly adopted.
