"""Safe SEO-only test for an existing Creator Studio thumbnail request.

This script reads the saved request manifest and calls the same metadata
generator used by the live scheduler. It never initializes YouTube or creates
a broadcast, uploads media, or changes scheduling state.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

LIVE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = LIVE_ROOT.parents[1]
sys.path.insert(0, str(LIVE_ROOT))

import live_scheduler as live  # noqa: E402


def main() -> None:
    request_id = os.environ.get("STUDIO_REQUEST_ID", "").strip()
    if not request_id or not all(c.isalnum() or c in "-_" for c in request_id):
        raise ValueError("A valid existing STUDIO_REQUEST_ID is required.")

    manifest_path = REPO_ROOT / "studio" / "generated-thumbnails" / f"{request_id}.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Saved thumbnail manifest not found for request: {request_id}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("request_id") != request_id:
        raise ValueError("Request ID does not match the saved thumbnail manifest.")
    if manifest.get("safety", {}).get("youtube_api_called") is not False:
        raise ValueError("Thumbnail manifest failed the no-YouTube-API safety check.")

    request = manifest.get("request")
    if not isinstance(request, dict):
        raise ValueError("Saved request data is missing.")
    source_text = str(request.get("source_text", "")).strip()
    if not source_text or len(source_text) > 20000 or request.get("topic") != request.get("source_text"):
        raise ValueError("Saved full lesson text is missing, too long, or inconsistent.")

    programme_key = manifest.get("programme")
    if programme_key not in ("bhagavad_gita", "shiv_puran"):
        raise ValueError("Saved programme is invalid.")
    programme = "bhagavadgita" if programme_key == "bhagavad_gita" else "shivpuran"

    topic_lines = [line.strip() for line in str(request.get("topic", "")).splitlines() if line.strip()]
    topic_label = (topic_lines[0] if topic_lines else source_text)[:180]
    subject = str(manifest.get("subject") or "").strip()
    tiny_title = str(manifest.get("tiny_title") or "").strip()
    chapter_details = str(request.get("chapter_details") or subject).strip()
    lesson_title = " — ".join(x for x in (chapter_details, topic_label) if x) or topic_label

    lesson = {
        "title": lesson_title,
        "prasang_details": "",
        "user_hook": tiny_title,
        "manual_thumbnail_title": tiny_title,
        "manual_thumbnail_lesson": subject,
        "user_source_text": source_text,
        "user_source_text_limit": 20000,
        "source_provenance": {
            "source_type": "user_supplied_full_lesson",
            "description": "Complete lesson text saved by the user in Creator Studio. No scripture lookup is performed."
        }
    }

    if programme == "bhagavadgita" and request.get("verse_start") and request.get("verse_end"):
        chapter = int(request.get("chapter") or 0)
        start = int(request["verse_start"])
        end = int(request["verse_end"])
        if not 1 <= chapter <= 18 or not 1 <= start <= end:
            raise ValueError("Saved Bhagavad Gita chapter/verse range is invalid.")
        lesson.update({
            "chapter": chapter,
            "verse_start": start,
            "verse_end": end,
            "verse_range": f"श्लोक {start}–{end}",
        })

    if not os.environ.get("CLOUDFLARE_API_TOKEN") or not os.environ.get("CLOUDFLARE_ACCOUNT_ID"):
        raise RuntimeError("Cloudflare credentials are missing.")
    # Deliberately do not pass GPT/Gemini credentials: this validates Cloudflare alone.
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.pop("GEMINI_API_KEY", None)

    print(f"SAFE SEO TEST — request {request_id}; programme={programme}")
    print("YouTube API: NOT initialized; no broadcast/upload/schedule operation is possible.")
    title, description, tags = live.generate_youtube_metadata(programme, lesson, research_context=[])
    if not title or not description or not tags:
        raise RuntimeError("Cloudflare metadata validation returned incomplete fields.")

    result = {
        "request_id": request_id,
        "provider": "Cloudflare Workers AI (only)",
        "title": title,
        "description": description,
        "description_characters": len(description),
        "tags": tags,
        "tag_count": len(tags),
        "thumbnail_hook": lesson.get("thumbnail_hook"),
        "broadcast_created": False,
        "youtube_api_called": False,
    }
    output = REPO_ROOT / "studio" / "generated-thumbnails" / f"{request_id}.cloudflare-seo-test.json"
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PASS: Cloudflare generated metadata and all existing validations passed.")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
