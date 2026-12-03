# Legacy local-PDF adapter note

This adapter was copied with the original AI Manager module and its original tests.
It is not called by the new Creator Studio custom Live entrypoint.

Creator Studio does not check out, sync, or store the Bhagavad Gita or Shiva Purana PDFs.
The active Live workflows use online, chapter-scoped source retrieval in
`modules/live_scheduler/scripture_web_sources.py` and the existing verse-by-verse
Bhagavad Gita online adapter in `modules/live_scheduler/live_scheduler.py`.

Do not re-enable any PDF-sync workflow or add scripture PDFs to this repository.
