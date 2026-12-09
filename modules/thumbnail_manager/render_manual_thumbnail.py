"""Generate an approval preview from the copied, approved AI Manager master template.

This path is intentionally offline: it does not call an image-generation API,
YouTube, Facebook, or any external publishing endpoint.
"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from pathlib import Path
import sys

MODULE_ROOT = Path(__file__).resolve().parent
REPO_ROOT = MODULE_ROOT.parents[1]
sys.path.insert(0, str(MODULE_ROOT))

from src.thumbnail_composer import compose_thumbnail  # noqa: E402

def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required input: {name}")
    return value

def main() -> None:
    request_id = required("STUDIO_REQUEST_ID")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{2,63}", request_id):
        raise ValueError("STUDIO_REQUEST_ID may contain only letters, digits, '_' and '-' (3-64 chars).")

    saved_manifest_path = REPO_ROOT / "studio" / "generated-thumbnails" / f"{request_id}.json"
    saved_request = {}
    saved_programme = ""
    if saved_manifest_path.is_file():
        saved_manifest = json.loads(saved_manifest_path.read_text(encoding="utf-8"))
        saved_request = saved_manifest.get("request", {})
        saved_programme = str(saved_manifest.get("programme", ""))
    programme = os.getenv("STUDIO_PROGRAMME", "").strip() or saved_programme
    if programme not in ("bhagavad_gita", "shiv_puran"):
        raise ValueError("STUDIO_PROGRAMME must be bhagavad_gita or shiv_puran.")
    live_title = os.getenv("STUDIO_LIVE_TITLE", "").strip() or str(saved_request.get("live_title", "")).strip()
    if len(live_title) > 100:
        raise ValueError("YouTube Live Title अधिकतम 100 अक्षर का होना चाहिए।")
    tiny_title = os.getenv("STUDIO_TINY_TITLE", "").strip()
    metadata_path = os.getenv("STUDIO_METADATA_PATH", "").strip()
    metadata = {}
    if metadata_path:
        metadata_file = REPO_ROOT / metadata_path
        if metadata_file.is_file():
            metadata = json.loads(metadata_file.read_text(encoding="utf-8"))
    if not tiny_title:
        tiny_title = str(metadata.get("thumbnail_hook", "")).strip()
    subject = os.getenv("STUDIO_SUBJECT", "").strip() or str(saved_request.get("subject", "")).strip()
    topic = os.getenv("STUDIO_TOPIC", "").strip() or str(saved_request.get("topic", "")).strip()
    date_text = os.getenv("STUDIO_DATE", "").strip() or str(saved_request.get("date", "")).strip()
    time_text = os.getenv("STUDIO_TIME", "").strip() or str(saved_request.get("time", "")).strip()
    privacy = os.getenv("STUDIO_PRIVACY", "").strip() or str(saved_request.get("privacy", "public")).strip()
    playlist_id = os.getenv("STUDIO_PLAYLIST_ID", "").strip() or str(saved_request.get("playlist_id", "")).strip()
    chapter = os.getenv("STUDIO_GITA_CHAPTER", "").strip() or str(saved_request.get("chapter", "")).strip()
    verse_start = os.getenv("STUDIO_GITA_VERSE_START", "").strip() or str(saved_request.get("verse_start", "")).strip()
    verse_end = os.getenv("STUDIO_GITA_VERSE_END", "").strip() or str(saved_request.get("verse_end", "")).strip()
    shiv_pdf_start_page = os.getenv("STUDIO_SHIV_PDF_START_PAGE", "").strip() or str(saved_request.get("shiv_pdf_start_page", "")).strip()
    shiv_pdf_end_page = os.getenv("STUDIO_SHIV_PDF_END_PAGE", "").strip() or str(saved_request.get("shiv_pdf_end_page", "")).strip()
    reference_only_gita = programme == "bhagavad_gita" and bool(chapter and verse_start and verse_end)
    if not all((subject, date_text, time_text)) or (not topic and not reference_only_gita):
        raise ValueError("Original preview request details are missing; Gita reference-only mode needs chapter and verse numbers.")
    if len(tiny_title) > 30 or len(subject) > 180:
        raise ValueError("Thumbnail Tiny Subject must be at most 30 characters; Subject at most 180.")
    if len(topic) > 20000:
        raise ValueError("पूरा पाठ 20,000 अक्षरों से अधिक है।")
    if privacy not in ("public", "unlisted", "private"):
        raise ValueError("STUDIO_PRIVACY must be public, unlisted, or private.")
    datetime.strptime(date_text, "%Y-%m-%d")
    datetime.strptime(time_text, "%H:%M")

    output_dir = REPO_ROOT / "studio" / "generated-thumbnails"
    output_dir.mkdir(parents=True, exist_ok=True)
    image_path = output_dir / f"{request_id}.png"

    result = compose_thumbnail(
        None,
        image_path,
        tiny_title,
        video={
            "programme": programme,
            "manual_thumbnail_title": tiny_title,
            "manual_thumbnail_lesson": subject,
        },
    )

    manifest = {
        "request_id": request_id,
        "programme": programme,
        "live_title": live_title,
        "generated_title": str(metadata.get("title", live_title)),
        "title_options": metadata.get("title_options", []),
        "recommended_title_index": metadata.get("recommended_title_index", 0),
        "recommended_title_reason": metadata.get("recommended_title_reason", ""),
        "tiny_title": tiny_title,
        "tiny_title_options": metadata.get("tiny_title_options", []),
        "recommended_tiny_title_index": metadata.get("recommended_tiny_title_index", 0),
        "recommended_tiny_title_reason": metadata.get("recommended_tiny_title_reason", ""),
        "selected_title": os.getenv("STUDIO_SELECTED_TITLE", "").strip(),
        "subject": subject,
        "request": {
            "live_title": live_title,
            "generated_title": str(metadata.get("title", live_title)),
            "title_options": metadata.get("title_options", []),
            "recommended_title_index": metadata.get("recommended_title_index", 0),
            "recommended_title_reason": metadata.get("recommended_title_reason", ""),
            "topic": topic,
            "source_text": topic,
            "date": date_text,
            "time": time_text,
            "privacy": privacy,
            "playlist_id": playlist_id,
            "chapter_details": subject,
            "chapter": os.getenv("STUDIO_GITA_CHAPTER", "").strip() or str(saved_request.get("chapter", "")).strip(),
            "verse_start": os.getenv("STUDIO_GITA_VERSE_START", "").strip() or str(saved_request.get("verse_start", "")).strip(),
            "verse_end": os.getenv("STUDIO_GITA_VERSE_END", "").strip() or str(saved_request.get("verse_end", "")).strip(),
            "shiv_pdf_start_page": shiv_pdf_start_page,
            "shiv_pdf_end_page": shiv_pdf_end_page,
        },
        "image_path": image_path.relative_to(REPO_ROOT).as_posix(),
        "created_at": datetime.now().astimezone().isoformat(),
        "composition": result,
        "safety": {
            "master_template_only": True,
            "ai_image_api_called": False,
            "youtube_api_called": False,
            "facebook_api_called": False,
            "published": False,
        },
    }
    manifest_path = output_dir / f"{request_id}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Thumbnail preview created: {image_path.relative_to(REPO_ROOT)}")
    print(f"Manifest created: {manifest_path.relative_to(REPO_ROOT)}")
    print("Safety check: no publishing APIs or image-generation APIs were called.")

if __name__ == "__main__":
    main()
