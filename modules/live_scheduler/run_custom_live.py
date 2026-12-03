"""Create one custom YouTube Live broadcast from an approved Creator Studio request.

This entrypoint deliberately does not call the old sequential lesson/progress
functions or the old Live Scheduler thumbnail generator.
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

LIVE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = LIVE_ROOT.parents[1]
THUMBNAIL_ROOT = REPO_ROOT / "modules" / "thumbnail_manager"
sys.path.insert(0, str(THUMBNAIL_ROOT))
sys.path.insert(0, str(LIVE_ROOT))

import live_scheduler as live  # noqa: E402
from scripture_web_sources import fetch_shiv_puran_online  # noqa: E402


def req(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required input: {name}")
    return value


def optional(name: str) -> str:
    return os.getenv(name, "").strip()


def read_source_text(programme: str, lesson: dict) -> str:
    supplied = optional("STUDIO_SOURCE_TEXT")
    if supplied:
        supplied = supplied.replace("\\r\\n", "\n").replace("\\n", "\n").replace("\\r", "\n")
        if len(supplied) > 20000:
            raise ValueError("Source text exceeds 20,000 characters.")
        lesson["source_provenance"] = {
            "source_type": "user_supplied",
            "description": "Exact source passage supplied through the Creator Studio dashboard.",
        }
        return supplied

    # Bhagavad Gita verses are fetched online one-by-one by
    # live.generate_youtube_metadata() from the VedicScriptures endpoint.
    if programme == "bhagavadgita":
        return ""

    # For Shiv Puran, retrieve only the selected chapter from the online Sanskrit
    # source. No PDF checkout, file sync, or local scripture corpus is required.
    chapter_details = optional("STUDIO_CHAPTER_DETAILS")
    khanda_name = optional("STUDIO_KHANDA_NAME") or chapter_details
    result = fetch_shiv_puran_online(
        chapter=lesson.get("chapter"),
        khanda_name=khanda_name,
        title=lesson.get("title", ""),
    )
    lesson["source_provenance"] = {
        "source_type": "online_sanskrit_primary_text",
        "source_edition": result["source_edition"],
        "section_title": result["section_title"],
        "source_title": result["source_title"],
        "source_language": result["source_language"],
        "chapter": result["chapter"],
        "source_url": result["source_url"],
        "translation_url": result.get("translation_url"),
        "sanskrit_verse_count": result["sanskrit_verse_count"],
        "source_note": result["source_note"],
    }
    print(
        "Online Shiv Puran source:",
        json.dumps(lesson["source_provenance"], ensure_ascii=False),
    )
    return result["source_text"]


def load_approved_thumbnail(request_id: str, programme: str, tiny_title: str, subject: str) -> Path:
    base = REPO_ROOT / "studio" / "generated-thumbnails"
    image_path = base / f"{request_id}.png"
    manifest_path = base / f"{request_id}.json"
    if not image_path.is_file() or image_path.stat().st_size < 20000:
        raise RuntimeError(f"Approved thumbnail preview is missing or incomplete: {image_path}")
    if not manifest_path.is_file():
        raise RuntimeError("Thumbnail manifest is missing; refusing to schedule without provenance.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    expected = {
        "request_id": request_id,
        "programme": programme,
        "tiny_title": tiny_title,
        "subject": subject,
    }
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise RuntimeError(f"Thumbnail manifest mismatch for {key}; generate a fresh preview.")
    if manifest.get("safety", {}).get("youtube_api_called") is not False:
        raise RuntimeError("Thumbnail preview manifest does not pass the no-publish safety check.")
    return image_path


def find_same_time_request(youtube, scheduled_time: datetime, request_id: str):
    response = youtube.liveBroadcasts().list(
        part="id,snippet,status",
        broadcastStatus="upcoming",
        maxResults=50,
    ).execute()
    target = scheduled_time.replace(microsecond=0)
    marker = f"Creator Studio request: {request_id}"
    for item in response.get("items", []):
        raw = item.get("snippet", {}).get("scheduledStartTime")
        if not raw:
            continue
        existing = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        if existing.astimezone(live.TIMEZONE).replace(microsecond=0) != target:
            continue
        description = str(item.get("snippet", {}).get("description", ""))
        if marker in description:
            return item
        raise RuntimeError(
            "Another upcoming YouTube broadcast already occupies this exact time. "
            f"To protect the existing scheduler, no broadcast was created. Existing ID: {item.get('id')}"
        )
    return None


def main() -> None:
    approved = optional("STUDIO_APPROVED").lower() == "true"
    if not approved:
        raise RuntimeError("Approval gate is closed. STUDIO_APPROVED must be true.")

    request_id = req("STUDIO_REQUEST_ID")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,63}", request_id):
        raise ValueError("STUDIO_REQUEST_ID must be 3-64 safe letters, digits, hyphens or underscores.")
    programme_input = req("STUDIO_PROGRAMME")
    if programme_input not in ("bhagavad_gita", "shiv_puran"):
        raise ValueError("STUDIO_PROGRAMME must be bhagavad_gita or shiv_puran.")
    programme = "bhagavadgita" if programme_input == "bhagavad_gita" else "shivpuran"

    topic = req("STUDIO_TOPIC")
    if len(topic) > 8000:
        raise ValueError("Prasang description must not exceed 8,000 characters.")
    topic_lines = [line.strip() for line in topic.splitlines() if line.strip()]
    topic_label = (topic_lines[0] if topic_lines else topic)[:180]
    tiny_title = req("STUDIO_TINY_TITLE")
    subject = req("STUDIO_SUBJECT")
    chapter_details = optional("STUDIO_CHAPTER_DETAILS")
    chapter = optional("STUDIO_CHAPTER")
    date_text = req("STUDIO_DATE")
    time_text = req("STUDIO_TIME")
    privacy = optional("STUDIO_PRIVACY") or "public"
    if privacy not in ("public", "unlisted", "private"):
        raise ValueError("STUDIO_PRIVACY must be public, unlisted, or private.")

    scheduled_time = live.parse_date_time(date_text, time_text)
    if scheduled_time <= datetime.now(live.TIMEZONE):
        raise ValueError("The scheduled date/time must be in the future (Asia/Kolkata).")

    thumbnail_path = load_approved_thumbnail(
        request_id, programme_input, tiny_title, subject
    )

    lesson_title = " — ".join(x for x in (chapter_details, topic_label) if x) or topic_label
    lesson = {
        "title": lesson_title,
        "prasang_details": topic,
        "manual_thumbnail_title": tiny_title,
        "manual_thumbnail_lesson": subject,
        "chapter": int(chapter) if chapter else None,
    }

    if programme == "bhagavadgita":
        try:
            chapter_number = int(req("STUDIO_CHAPTER"))
            verse_start = int(req("STUDIO_VERSE_START"))
            verse_end = int(req("STUDIO_VERSE_END"))
        except ValueError:
            raise ValueError("For Bhagavad Gita, provide chapter and verse start/end as numbers.")
        verse_counts = [47, 72, 43, 42, 29, 47, 30, 28, 34, 42, 55, 20, 35, 27, 20, 24, 28, 78]
        if not 1 <= chapter_number <= 18:
            raise ValueError("Bhagavad Gita chapter must be between 1 and 18.")
        if not 1 <= verse_start <= verse_end <= verse_counts[chapter_number - 1]:
            raise ValueError(f"Invalid verse range for chapter {chapter_number}.")
        lesson.update({
            "chapter": chapter_number,
            "verse_start": verse_start,
            "verse_end": verse_end,
            "verse_range": f"श्लोक {verse_start}–{verse_end}",
        })

    source_text = read_source_text(programme, lesson)
    lesson["user_source_text"] = source_text
    lesson["user_source_text_limit"] = 20000

    print("Generating Hindi/English SEO metadata from the supplied or online scripture source…")
    title, description, tags = live.generate_youtube_metadata(programme, lesson)
    if not title or not description or not tags:
        raise RuntimeError("SEO generation returned incomplete metadata.")

    youtube = live.get_youtube_service()
    progress, progress_sha = live.get_progress()
    records = progress.setdefault("creator_studio_requests", {})
    record = records.get(request_id, {})
    marker = f"Creator Studio request: {request_id}"

    broadcast = None
    broadcast_id = record.get("broadcast_id") if isinstance(record, dict) else None
    if broadcast_id:
        broadcast = live.get_broadcast_by_id(youtube, broadcast_id)
        if not broadcast:
            raise RuntimeError(
                f"Creator Studio already recorded broadcast {broadcast_id}, but YouTube no longer returns it. "
                "Refusing to create a replacement automatically."
            )
    else:
        broadcast = find_same_time_request(youtube, scheduled_time, request_id)
        if broadcast:
            broadcast_id = broadcast["id"]
        else:
            description_with_marker = description.rstrip() + "\n\n" + marker
            body = {
                "snippet": {
                    "title": title,
                    "description": description_with_marker,
                    "scheduledStartTime": scheduled_time.isoformat(),
                    "tags": tags,
                    "categoryId": "22",
                },
                "status": {
                    "privacyStatus": privacy,
                    "selfDeclaredMadeForKids": False,
                },
                "contentDetails": {
                    "enableAutoStart": False,
                    "enableAutoStop": False,
                    "enableDvr": True,
                    "recordFromStart": True,
                    "enableEmbed": True,
                },
            }
            response = youtube.liveBroadcasts().insert(
                part="snippet,status,contentDetails",
                body=body,
            ).execute()
            broadcast_id = response["id"]

    # Store request -> broadcast mapping before thumbnail upload, so a retry never creates a duplicate.
    records[request_id] = {
        "request_id": request_id,
        "programme": programme,
        "topic": topic_label,
        "title": title,
        "scheduled_time": scheduled_time.isoformat(),
        "broadcast_id": broadcast_id,
        "thumbnail_path": thumbnail_path.relative_to(REPO_ROOT).as_posix(),
        "status": "broadcast_created_thumbnail_pending",
        "updated_at": datetime.now(live.TIMEZONE).isoformat(),
    }
    progress["creator_studio_requests"] = records
    live.save_progress(progress, progress_sha)

    live.upload_thumbnail(youtube, broadcast_id, str(thumbnail_path))
    live.verify_and_fix_tags(youtube, broadcast_id, tags)

    slot = {
        "key": programme,
        "privacyStatus": privacy,
        "playlist_id": optional("STUDIO_PLAYLIST_ID") or None,
    }
    if slot["playlist_id"]:
        live.ensure_playlist_assignment(youtube, slot["playlist_id"], broadcast_id)

    records[request_id]["status"] = "scheduled_thumbnail_uploaded"
    records[request_id]["updated_at"] = datetime.now(live.TIMEZONE).isoformat()
    records[request_id]["seo"] = {
        "title": title,
        "description": description,
        "tags": tags,
    }
    progress["creator_studio_requests"] = records
    live.save_progress(progress, None)

    print("CREATOR STUDIO LIVE SCHEDULED")
    print(json.dumps({
        "request_id": request_id,
        "programme": programme,
        "topic": topic,
        "title": title,
        "date_time": scheduled_time.isoformat(),
        "broadcast_id": broadcast_id,
        "thumbnail": str(thumbnail_path.relative_to(REPO_ROOT)),
        "status": records[request_id]["status"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
