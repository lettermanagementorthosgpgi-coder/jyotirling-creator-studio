import base64
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timezone, timedelta

API = "https://api.github.com"
REPO = os.environ["GITHUB_REPOSITORY"]
SOURCE_REPO = os.getenv("SOURCE_REPOSITORY", "lettermanagementorthosgpgi-coder/jyotirling-creator-studio")
GH_TOKEN = os.environ["GH_TOKEN"]
PAGE_TOKEN = os.environ["FACEBOOK_PAGE_ACCESS_TOKEN"]
PAGE_ID = os.environ["FACEBOOK_PAGE_ID"]
GRAPH_VERSION = os.getenv("META_GRAPH_VERSION", "v27.0")
QUEUE_PATH = "modules/facebook_publisher/facebook_queue/queue.json"
MAX_ZIP_BYTES = 180 * 1024 * 1024
MAX_VIDEO_BYTES = 150 * 1024 * 1024

def request_json(url, method="GET", data=None, headers=None, timeout=180):
    h = {"User-Agent": "Jyotirling-Facebook-Reels-Scheduler", "Accept": "application/vnd.github+json"}
    if headers:
        h.update(headers)
    # GitHub Contents API requires a JSON request body. Do not form-encode
    # dictionaries: that produces HTTP 400 "Problems parsing JSON".
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data is not None else None
    if body is not None:
        h.setdefault("Content-Type", "application/json; charset=utf-8")
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            if not raw:
                return {}
            try:
                return json.loads(raw.decode("utf-8"))
            except Exception:
                return {"raw": raw.decode("utf-8", errors="replace")}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise RuntimeError(f"HTTP {exc.code}: {detail}") from exc

def gh(path, method="GET", data=None, accept="application/vnd.github+json"):
    try:
        return request_json(API + path, method, data, {
            "Authorization": "Bearer " + GH_TOKEN,
            "Accept": accept,
            "X-GitHub-Api-Version": "2022-11-28",
        })
    except RuntimeError as exc:
        if "HTTP 404:" in str(exc) and method == "GET":
            return None
        raise

def load_queue():
    path = f"/repos/{REPO}/contents/{QUEUE_PATH}"
    current = gh(path)
    if not current:
        return {"queue": []}, None
    raw = base64.b64decode(current["content"])
    return json.loads(raw.decode("utf-8")), current["sha"]

def save_queue(obj):
    """Merge worker status changes without dropping new dashboard queue entries."""
    path = f"/repos/{REPO}/contents/{QUEUE_PATH}"

    def item_key(item):
        return (str(item.get("release_tag", "")), str(item.get("asset_id", item.get("asset_name", ""))))

    for attempt in range(1, 4):
        latest = gh(path)
        if latest and latest.get("content"):
            current_obj = json.loads(base64.b64decode(latest["content"]).decode("utf-8"))
            current_items = current_obj.get("queue", [])
        else:
            current_items = []

        merged = {}
        order = []
        for item in current_items:
            key = item_key(item)
            if key not in merged:
                order.append(key)
            merged[key] = item
        for item in obj.get("queue", []):
            key = item_key(item)
            if key not in merged:
                order.append(key)
            merged[key] = item

        obj["queue"] = [merged[key] for key in order]
        payload = {
            "message": "Update Facebook Reels publishing queue",
            "content": base64.b64encode(json.dumps(obj, ensure_ascii=False, indent=2).encode()).decode(),
            "branch": "main",
        }
        if latest and latest.get("sha"):
            payload["sha"] = latest["sha"]
        try:
            gh(path, "PUT", payload)
            return
        except RuntimeError as exc:
            if "HTTP 409:" not in str(exc) or attempt == 3:
                raise

def source_headers(accept="application/vnd.github+json"):
    headers = {"Accept": accept, "User-Agent": "Jyotirling-Facebook-Reels-Scheduler"}
    source_token = os.getenv("SOURCE_REPOSITORY_TOKEN", "")
    if source_token:
        headers["Authorization"] = "Bearer " + source_token
    return headers

def download_package(item):
    release_url = f"{API}/repos/{SOURCE_REPO}/releases/tags/{urllib.parse.quote(item['release_tag'], safe='')}"
    release = request_json(release_url, headers=source_headers())
    asset = next((a for a in release.get("assets", []) if int(a.get("id", -1)) == int(item["asset_id"])), None)
    if not asset:
        raise RuntimeError("Selected Short ZIP was not found in the source Release.")
    req = urllib.request.Request(asset["url"], headers=source_headers("application/octet-stream"))
    with urllib.request.urlopen(req, timeout=300) as response:
        archive_bytes = response.read(MAX_ZIP_BYTES + 1)
    if len(archive_bytes) > MAX_ZIP_BYTES:
        raise RuntimeError("Short ZIP exceeds the configured size limit.")
    with zipfile.ZipFile(io.BytesIO(archive_bytes)) as archive:
        safe_files = []
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or any(part in ("..", "") for part in name.split("/") if part != ""):
                raise RuntimeError("Unsafe ZIP member path rejected.")
            if info.file_size > MAX_VIDEO_BYTES:
                raise RuntimeError("A ZIP member exceeds the configured size limit.")
            if not info.is_dir():
                safe_files.append(name)
        metadata_names = [n for n in safe_files if n.lower().endswith("_metadata.json")]
        if len(metadata_names) != 1:
            raise RuntimeError("Package must contain exactly one *_metadata.json file.")
        metadata = json.loads(archive.read(metadata_names[0]).decode("utf-8-sig"))
        video_name = str(metadata.get("video_file", "")).replace("\\", "/")
        if video_name not in safe_files or not video_name.lower().endswith(".mp4"):
            raise RuntimeError("Metadata video_file does not identify a safe MP4 in the package.")
        video = archive.read(video_name)
        if not video or len(video) > MAX_VIDEO_BYTES:
            raise RuntimeError("MP4 is empty or exceeds the configured size limit.")
        return video, metadata

def build_facebook_description(item, metadata):
    # Keep the Hindi caption intact and append separately stored hashtags.
    description = str(item.get("description") or metadata.get("description") or "").strip()
    raw_hashtags = (
        metadata.get("hashtags")
        or metadata.get("hash_tags")
        or metadata.get("hashtag")
        or item.get("hashtags")
        or []
    )
    if isinstance(raw_hashtags, str):
        hashtag_values = re.findall(r"#[^\s,;]+|[^,;\n]+", raw_hashtags)
    elif isinstance(raw_hashtags, (list, tuple)):
        hashtag_values = raw_hashtags
    else:
        hashtag_values = []

    existing = {x.casefold() for x in re.findall(r"#[^\s#]+", description)}
    additions = []
    for value in hashtag_values:
        value = str(value).strip().strip(",;")
        if not value:
            continue
        if not value.startswith("#"):
            value = "#" + re.sub(r"\s+", "", value)
        else:
            value = "#" + re.sub(r"\s+", "", value[1:])
        value = value.rstrip(".,!?;:")
        if len(value) > 1 and value.casefold() not in existing:
            additions.append(value)
            existing.add(value.casefold())

    if additions:
        description = (description + "\n\n" if description else "") + " ".join(additions)
    return description[:5000]


def graph_post(path, params=None, binary=None, headers=None, timeout=600):
    url = f"https://graph.facebook.com/{GRAPH_VERSION}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    h = {"User-Agent": "Jyotirling-Facebook-Reels-Scheduler"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, data=binary, method="POST", headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1500]
        raise RuntimeError(f"Meta Graph API HTTP {exc.code}: {detail}") from exc

def publish_reel(item):
    video, metadata = download_package(item)
    title = str(item.get("title") or metadata.get("title") or "Jyotirling Shivmath")[:100]
    description = build_facebook_description(item, metadata)
    mode = item.get("publish_mode", "scheduled")
    if mode == "now":
        video_state = "PUBLISHED"
        scheduled_time = None
    else:
        scheduled = datetime.fromisoformat(str(item["scheduled_at"]).replace("Z", "+00:00"))
        if scheduled.tzinfo is None:
            raise RuntimeError("scheduled_at must include a timezone.")
        scheduled = scheduled.astimezone(timezone.utc)
        now = datetime.now(timezone.utc)
        if scheduled < now + timedelta(minutes=10):
            raise RuntimeError("Meta requires a scheduled Reel time at least 10 minutes in the future. Please choose a later time.")
        video_state = "SCHEDULED"
        scheduled_time = str(int(scheduled.timestamp()))

    started = graph_post(f"{PAGE_ID}/video_reels", {
        "upload_phase": "START",
        "access_token": PAGE_TOKEN,
    })
    video_id = str(started.get("video_id", ""))
    upload_url = started.get("upload_url")
    if not video_id or not upload_url:
        raise RuntimeError("Meta did not return a valid Reel upload session.")
    upload_headers = {
        "Authorization": "OAuth " + PAGE_TOKEN,
        "offset": "0",
        "file_size": str(len(video)),
        "Content-Type": "application/octet-stream",
    }
    req = urllib.request.Request(upload_url, data=video, method="POST", headers=upload_headers)
    try:
        with urllib.request.urlopen(req, timeout=600) as response:
            upload_result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise RuntimeError("Meta video transfer failed: " + exc.read().decode("utf-8", errors="replace")[:1200]) from exc
    if upload_result.get("success") is False:
        raise RuntimeError("Meta rejected the uploaded video binary.")

    finish_params = {
        "upload_phase": "FINISH",
        "video_id": video_id,
        "video_state": video_state,
        "title": title,
        "description": description,
        "access_token": PAGE_TOKEN,
    }
    if scheduled_time:
        finish_params["scheduled_publish_time"] = scheduled_time
    finished = graph_post(f"{PAGE_ID}/video_reels", finish_params)
    if finished.get("success") is not True and not finished.get("post_id"):
        raise RuntimeError("Meta did not confirm Reel finalization: " + json.dumps(finished)[:1000])
    return {"facebook_video_id": video_id, "facebook_post_id": finished.get("post_id"), "facebook_state": video_state}

def main():
    if not PAGE_TOKEN or not PAGE_ID:
        raise RuntimeError("Missing FACEBOOK_PAGE_ACCESS_TOKEN or FACEBOOK_PAGE_ID GitHub Secret.")

    obj, _ = load_queue()
    entries = obj.setdefault("queue", [])
    pending = [x for x in entries if x.get("status") == "pending" and x.get("approved") is True]
    if not pending:
        print("No approved Facebook items pending.")
        return

    # Separate scheduled Reels from immediate posts. Scheduled posts must be
    # submitted to Meta before immediate posts so a backlog cannot make them late.
    now = datetime.now(timezone.utc)
    scheduled_items = []
    immediate_items = []
    queue_changed = False

    for item in pending:
        if item.get("publish_mode", "scheduled") == "now":
            # Do not unexpectedly publish old "publish now" entries after an outage.
            try:
                created = datetime.fromisoformat(str(item["created_at"]).replace("Z", "+00:00"))
                if created.tzinfo is None:
                    raise ValueError("created_at must include a timezone.")
                created = created.astimezone(timezone.utc)
            except Exception as exc:
                item["status"] = "error"
                item["error"] = "Invalid created_at value: " + str(exc)[:500]
                item["processed_at"] = datetime.now(timezone.utc).isoformat()
                print("FACEBOOK REEL SKIPPED", item.get("asset_name"), item["error"])
                queue_changed = True
                continue
            if now - created > timedelta(minutes=30):
                item["status"] = "error"
                item["error"] = "Immediate queue item is older than 30 minutes; skipped to prevent an unexpected late publication."
                item["processed_at"] = datetime.now(timezone.utc).isoformat()
                print("FACEBOOK REEL SKIPPED", item.get("asset_name"), item["error"])
                queue_changed = True
                continue
            immediate_items.append(item)
            continue

        try:
            scheduled = datetime.fromisoformat(str(item["scheduled_at"]).replace("Z", "+00:00"))
            if scheduled.tzinfo is None:
                raise ValueError("scheduled_at must include a timezone.")
            scheduled = scheduled.astimezone(timezone.utc)
        except Exception as exc:
            item["status"] = "error"
            item["error"] = "Invalid scheduled_at value: " + str(exc)[:500]
            item["processed_at"] = datetime.now(timezone.utc).isoformat()
            print("FACEBOOK REEL ERROR", item.get("asset_name"), item["error"])
            queue_changed = True
            continue

        # Meta requires at least 10 minutes' lead time for scheduled publishing.
        # Expired/too-close items are marked as errors, never silently published now.
        if scheduled < now + timedelta(minutes=10):
            item["status"] = "error"
            item["error"] = (
                "Scheduled time has passed or is less than 10 minutes away. "
                "It was not published automatically; please add it again with a later time."
            )
            item["processed_at"] = datetime.now(timezone.utc).isoformat()
            print("FACEBOOK REEL SKIPPED", item.get("asset_name"), item["error"])
            queue_changed = True
            continue

        scheduled_items.append(item)

    if queue_changed:
        save_queue(obj)

    # Earliest scheduled publication is submitted first; immediate posts follow.
    ordered = sorted(
        scheduled_items,
        key=lambda x: str(x.get("scheduled_at") or "")
    )
    ordered.extend(
        sorted(immediate_items, key=lambda x: str(x.get("created_at") or ""))
    )

    if not ordered:
        print("No valid approved Facebook items remain pending.")
        return

    for index, item in enumerate(ordered):
        item["status"] = "uploading"
        item["started_at"] = datetime.now(timezone.utc).isoformat()
        save_queue(obj)
        try:
            result = publish_reel(item)
            item.update(result)
            item["status"] = "scheduled" if result["facebook_state"] == "SCHEDULED" else "published"
            item["processed_at"] = datetime.now(timezone.utc).isoformat()
            item["message"] = "Meta confirmed the Reel submission."
            print(item["message"], item.get("asset_name"), item.get("status"))
        except Exception as exc:
            item["status"] = "error"
            item["error"] = str(exc)[:1800]
            item["processed_at"] = datetime.now(timezone.utc).isoformat()
            print("FACEBOOK REEL ERROR", item.get("asset_name"), item["error"])
        save_queue(obj)
        if index < len(ordered) - 1:
            print("Waiting 5 minutes before processing the next Facebook Reel.")
            time.sleep(300)


if __name__ == "__main__":
    main()
