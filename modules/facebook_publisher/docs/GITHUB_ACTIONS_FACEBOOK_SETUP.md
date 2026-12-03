# GitHub-only Facebook Reels setup

The Facebook publishing backend runs in the GitHub repository `lettermanagementorthosgpgi-coder/jyotirling-shorts-review-dashboard`. The one-file browser dashboard is hosted separately at `https://jyotirlingshivmath.in/facebook-upload.html`. The browser writes the queue to this repository; GitHub Actions performs the upload. No Render account or separate server is required.

## 1. Facebook Page secrets

In the Dashboard repository:

1. Open **Settings → Secrets and variables → Actions**.
2. Add `FACEBOOK_PAGE_ACCESS_TOKEN` with the Page Access Token for Page ID `220330131330351`.
3. Add `FACEBOOK_PAGE_ID` with value `220330131330351`.
4. `SOURCE_REPOSITORY_TOKEN` is only required if the Live source repository is private. The current Live source repository is public.

Do not paste the Facebook Page Token into ChatGPT, the HTML file, the queue JSON, or a commit.

## 2. Browser GitHub token

Create a Fine-grained Personal Access Token with access to the Dashboard repository:
- **Contents: Read and write** — read Releases/queue and write approved queue entries.
- **Actions: Read and write** (or the minimum Actions write permission supported by GitHub) — dispatch the publishing workflow after approval.

The Live source repository is currently public, so it does not need to be added to the token's repository access. If it becomes private, grant Contents read-only and configure `SOURCE_REPOSITORY_TOKEN` in Actions Secrets for the worker.

Enter the GitHub token directly in the browser dashboard. It stays in session storage by default. Selecting the remember option stores it in local storage, which is not encrypted; avoid that option on shared computers.

## 3. Publishing flow

1. Open `https://jyotirlingshivmath.in/facebook-upload.html`.
2. Connect GitHub using the Fine-grained token.
3. Choose the Friday Release and load individual ZIP packages.
4. Preview each Short and edit its title and caption.
5. Choose **Publish now** or a future date/time.
6. Press **Approve & Add to Facebook Queue** only when the Short is ready.
7. The page writes the approved item to `facebook_queue/queue.json` and requests an immediate GitHub Actions run.
8. The workflow also checks the queue automatically every 5 minutes.
9. GitHub Actions downloads the ZIP, uploads its MP4 through Meta's Page Reels API, and updates the queue status/history.

When multiple pending videos are processed in one run, the worker waits 5 minutes between consecutive videos. For scheduled publishing, the worker submits the Reel to Meta with `video_state=SCHEDULED` and `scheduled_publish_time`; Meta handles the actual release time. Immediate publishing uses `video_state=PUBLISHED`.

## 4. Important boundaries

- The website HTML and the Dashboard backend are intentionally in separate repositories. This mirrors the website-frontend plus GitHub-queue/Actions pattern used by the YouTube uploader.
- The existing YouTube uploader, Shorts Creator, Live Scheduler, and Live source repository are separate and must not be changed by Facebook workflow maintenance.
- Never re-run an item marked `uploading` or `error` blindly. Check the Facebook Page first to avoid duplicate publication.
- A successful HTTP upload alone is not enough: the worker requires Meta's final response before marking an item scheduled/published.
- GitHub Actions schedule times are not exact. Meta's own scheduled publishing is used for the actual publication time.
