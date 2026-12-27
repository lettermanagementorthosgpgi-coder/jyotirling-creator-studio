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


def req(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"Missing required input: {name}")
    return value


def optional(name: str) -> str:
    return os.getenv(name, "").strip()


def apply_selected_localizations(youtube, video_id: str, hindi_title: str, hindi_description: str) -> dict:
    """Update only English/Bengali localizations already present on this scheduled video."""
    video_response = youtube.videos().list(
        part="snippet,localizations",
        id=video_id,
    ).execute()
    items = video_response.get("items", [])
    if not items:
        raise RuntimeError(f"YouTube video {video_id} was not found for localization update.")

    video = items[0]
    snippet = video.get("snippet", {})
    localizations = dict(video.get("localizations") or {})
    selected = {}
    for language_key in localizations:
        base_language = str(language_key).lower().split("-", 1)[0]
        if base_language in ("en", "bn"):
            selected[language_key] = base_language

    if not selected:
        # Always mark Hindi as the default, even when no extra language was selected.
        # Updating only the snippet part leaves every existing localization untouched.
        default_snippet = {
            "title": str(snippet.get("title") or hindi_title)[:100],
            "description": str(snippet.get("description") or hindi_description)[:5000],
            "categoryId": str(snippet.get("categoryId") or "22"),
            "tags": list(snippet.get("tags") or []),
            "defaultLanguage": "hi",
        }
        if snippet.get("defaultAudioLanguage"):
            default_snippet["defaultAudioLanguage"] = snippet["defaultAudioLanguage"]
        youtube.videos().update(
            part="snippet",
            body={"id": video_id, "snippet": default_snippet},
        ).execute()
        print(
            "LOCALIZATIONS_SKIPPED: English/Bengali are not present in the video's "
            "saved YouTube Studio language entries. Hindi set as default; no extra "
            "language was added.",
            flush=True,
        )
        return {"default_language": "hi", "updated": []}

    if live.genai is None:
        raise RuntimeError("google-genai package is unavailable; cannot translate selected localizations.")
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not gemini_key:
        raise RuntimeError("GEMINI_API_KEY is missing; selected language entries were not changed.")

    language_names = sorted(set(selected.values()))
    prompt = (
        "You are a professional translator and YouTube metadata editor. "
        "Translate the Hindi YouTube title and complete description below into the requested languages. "
        'Return ONLY valid JSON with this exact shape: {"en":{"title":"...","description":"..."},'
        '"bn":{"title":"...","description":"..."}}. Include only requested language keys. '
        "English must be natural international English. Bengali must be natural standard Bengali script. "
        "Preserve all facts, names, chapter/verse references, devotional meaning, URLs and channel identity. "
        "Do not invent content, omit paragraphs, or leave Hindi sentences untranslated. "
        "Keep hashtags as hashtags; preserve URLs exactly. Titles must be at most 100 characters. "
        "Descriptions must be at most 5000 characters.\n\n"
        "Requested language keys: " + ", ".join(language_names) + "\n\n"
        "Hindi title:\n" + hindi_title + "\n\n"
        "Hindi description:\n" + hindi_description
    )
    client = live.genai.Client(api_key=gemini_key)
    response = client.models.generate_content(model=live.GEMINI_MODEL, contents=[prompt])
    raw_text = str(getattr(response, "text", "") or "").strip()
    raw_text = re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$", "", raw_text, flags=re.IGNORECASE)
    try:
        translated = json.loads(raw_text)
    except json.JSONDecodeError as error:
        raise RuntimeError("Gemini localization response was not valid JSON.") from error

    updated_languages = []
    for language_key, base_language in selected.items():
        result = translated.get(base_language)
        if not isinstance(result, dict):
            raise RuntimeError(f"Gemini did not return the selected {language_key} localization.")
        translated_title = str(result.get("title", "")).strip()
        translated_description = str(result.get("description", "")).strip()
        if not translated_title or len(translated_title) > 100:
            raise RuntimeError(f"Invalid {language_key} localized title (must be 1-100 characters).")
        if not translated_description or len(translated_description) > 5000:
            raise RuntimeError(f"Invalid {language_key} localized description (must be 1-5000 characters).")
        locale_entry = dict(localizations.get(language_key) or {})
        locale_entry.update({"title": translated_title, "description": translated_description})
        localizations[language_key] = locale_entry
        updated_languages.append(language_key)

    # Preserve Hindi's primary title/description and all existing video snippet fields.
    updated_snippet = {
        "title": str(snippet.get("title") or hindi_title)[:100],
        "description": str(snippet.get("description") or hindi_description)[:5000],
        "categoryId": str(snippet.get("categoryId") or "22"),
        "tags": list(snippet.get("tags") or []),
        "defaultLanguage": "hi",
    }
    if snippet.get("defaultAudioLanguage"):
        updated_snippet["defaultAudioLanguage"] = snippet["defaultAudioLanguage"]

    youtube.videos().update(
        part="snippet,localizations",
        body={
            "id": video_id,
            "snippet": updated_snippet,
            "localizations": localizations,
        },
    ).execute()

    print(
        "LOCALIZATIONS_UPDATED: " + ", ".join(updated_languages)
        + "; Hindi remains the default language.",
        flush=True,
    )
    return {"default_language": "hi", "updated": updated_languages}


def save_request_status(request_id: str, status: str, message: str, attempt: int = 0) -> None:
    """Publish truthful per-request progress for the Creator Studio dashboard."""
    import base64

    path = f"studio/generated-thumbnails/{request_id}.status.json"
    document = {
        "request_id": request_id,
        "status": status,
        "message": message,
        "attempt": attempt,
        "max_attempts": 3,
        "updated_at": datetime.now(live.TIMEZONE).isoformat(),
        "assets": {
            "thumbnail": True,
            "seo_title": True,
            "tiny_title": True,
        },
    }
    try:
        current = live.github_request(f"contents/{path}")
        payload = {
            "message": f"Update Creator Studio request status {request_id}",
            "content": base64.b64encode(
                json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
            ).decode("ascii"),
        }
        if current and current.get("sha"):
            payload["sha"] = current["sha"]
        saved = live.github_request(f"contents/{path}", method="PUT", payload=payload)
        if not saved:
            raise RuntimeError("GitHub status file was not saved.")
        print(f"CREATOR_STUDIO_STATUS: {json.dumps(document, ensure_ascii=False)}", flush=True)
    except Exception as error:
        # Status persistence must never hide the primary metadata/scheduling error.
        print(f"CREATOR_STUDIO_STATUS_WRITE_WARNING: {error}", flush=True)



def read_source_text(supplied: str, lesson: dict) -> str:
    """Read the saved lesson text or concise episode reference; caller resolves references when needed."""
    if not supplied:
        raise ValueError("इस Request ID के साथ पूरा Lesson सुरक्षित नहीं मिला। नया Thumbnail Preview बनाएं।")
    if len(supplied) > 20000:
        raise ValueError("पूरा पाठ 20,000 अक्षरों से अधिक है।")
    lesson["source_provenance"] = {
        "source_type": "user_supplied_full_lesson",
        "description": "Complete lesson text pasted by the user in Creator Studio and saved in the private repository; no scripture lookup is performed.",
    }
    return supplied

def load_approved_thumbnail(request_id: str) -> tuple[Path, dict]:
    base = REPO_ROOT / "studio" / "generated-thumbnails"
    image_path = base / f"{request_id}.png"
    manifest_path = base / f"{request_id}.json"
    if not image_path.is_file() or image_path.stat().st_size < 20000:
        raise RuntimeError(f"Approved thumbnail preview is missing or incomplete: {image_path}")
    if not manifest_path.is_file():
        raise RuntimeError("Thumbnail manifest is missing; refusing to schedule without provenance.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("request_id") != request_id:
        raise RuntimeError("Thumbnail manifest Request ID mismatch.")
    request = manifest.get("request")
    if not isinstance(request, dict):
        raise RuntimeError("इस पुराने Thumbnail में पूरा request data नहीं है। Dashboard से नया Preview बनाएं।")
    if manifest.get("safety", {}).get("youtube_api_called") is not False:
        raise RuntimeError("Thumbnail preview manifest does not pass the no-publish safety check.")
    required_fields = ("date", "time", "privacy")
    missing = [key for key in required_fields if not str(request.get(key, "")).strip()]
    if missing:
        raise RuntimeError("Request ID के साथ आवश्यक विवरण सुरक्षित नहीं हैं: " + ", ".join(missing))
    if request.get("topic", "") != request.get("source_text", ""):
        raise RuntimeError("Saved lesson text mismatch; refusing to schedule.")
    if len(str(request.get("source_text", ""))) > 20000:
        raise RuntimeError("पूरा पाठ 20,000 अक्षरों से अधिक है।")
    if manifest.get("programme") not in ("bhagavad_gita", "shiv_puran"):
        raise RuntimeError("Saved programme is invalid.")
    if manifest.get("programme") == "shiv_puran" and not str(request.get("source_text", "")).strip():
        raise RuntimeError("शिव पुराण के लिए पूरा पाठ सुरक्षित नहीं मिला।")
    if manifest.get("programme") == "bhagavad_gita":
        if not all(str(request.get(k, "")).strip() for k in ("chapter", "verse_start", "verse_end")):
            raise RuntimeError("गीता के लिए अध्याय और श्लोक सीमा सुरक्षित नहीं है।")
    if not manifest.get("tiny_title") or not manifest.get("subject"):
        raise RuntimeError("Thumbnail title/subject missing from manifest.")
    return image_path, manifest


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
    thumbnail_path, manifest = load_approved_thumbnail(request_id)
    request = manifest["request"]
    programme_input = manifest["programme"]
    programme = "bhagavadgita" if programme_input == "bhagavad_gita" else "shivpuran"
    live_title = str(request.get("live_title") or "").strip()
    if len(live_title) > 100:
        raise ValueError("Saved YouTube Live Title 100 characters से अधिक है; नया Preview बनाएं।")
    topic = str(request.get("topic", "") or "")
    source_text = str(request.get("source_text", "") or "")
    topic_lines = [line.strip() for line in topic.splitlines() if line.strip()]
    if topic_lines:
        topic_label = topic_lines[0][:180]
    elif programme_input == "bhagavad_gita":
        if str(request.get("verse_start")) == str(request.get("verse_end")):
            topic_label = f"अध्याय {request.get('chapter')} | श्लोक {request.get('verse_start')}"
        else:
            topic_label = f"अध्याय {request.get('chapter')} | श्लोक {request.get('verse_start')}–{request.get('verse_end')}"
    else:
        topic_label = str(request.get("subject", "आज का पाठ"))[:180]
    tiny_title = manifest["tiny_title"]
    subject = manifest["subject"]
    chapter_details = str(request.get("chapter_details") or subject).strip()
    chapter = str(request.get("chapter") or "").strip()
    date_text = str(request["date"]).strip()
    time_text = str(request["time"]).strip()
    privacy = str(request.get("privacy") or "public").strip()
    if privacy not in ("public", "unlisted", "private"):
        raise ValueError("Saved YouTube privacy status is invalid.")
    playlist_id = str(request.get("playlist_id") or "").strip()

    scheduled_time = live.parse_date_time(date_text, time_text)
    if scheduled_time <= datetime.now(live.TIMEZONE):
        raise ValueError("The scheduled date/time must be in the future (Asia/Kolkata).")

    lesson_title = chapter_details if chapter_details and chapter_details == topic_label else (" — ".join(x for x in (chapter_details, topic_label) if x) or topic_label)
    lesson = {
        "title": lesson_title,
        "prasang_details": "",
        "user_hook": tiny_title,
        "manual_thumbnail_title": tiny_title,
        "manual_thumbnail_lesson": subject,
        "chapter": int(chapter) if chapter else None,
        "user_chapter_reference": chapter_details or subject,
    }

    if programme == "bhagavadgita" and request.get("verse_start") and request.get("verse_end"):
        try:
            chapter_number = int(chapter)
            verse_start = int(request["verse_start"])
            verse_end = int(request["verse_end"])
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

    if source_text:
        source_text = read_source_text(source_text, lesson)
        if programme == "shivpuran":
            if live.is_shiv_puran_reference(source_text):
                # The short topic is a search cue; the user's chapter reference remains unchanged.
                lesson["prasang_details"] = source_text
                online_source = live.fetch_shiv_puran_reference(
                    source_text,
                    lesson.get("user_chapter_reference"),
                )
                source_text = online_source["source_text"]
                lesson["source_provenance"] = {
                    "source_type": "online_sanskrit_primary_text",
                    "source_title": online_source["source_title"],
                    "section_title": online_source["section_title"],
                    "chapter": online_source["chapter"],
                    "source_url": online_source["source_url"],
                    "translation_url": online_source.get("translation_url"),
                    "source_note": online_source["source_note"],
                    "sanskrit_verse_count": online_source.get("sanskrit_verse_count", 0),
                }
            else:
                lesson["source_provenance"] = {
                    "source_type": "user_supplied",
                    "description": "Complete source text supplied by the user.",
                }
    elif programme == "bhagavadgita" and lesson.get("verse_range"):
        lesson["source_provenance"] = {
            "source_type": "online_verse_api",
            "source_title": "VedicScriptures — Bhagavad Gita verse API",
            "chapter": lesson["chapter"],
            "verse_start": lesson["verse_start"],
            "verse_end": lesson["verse_end"],
            "source_url": f"https://vedicscriptures.github.io/slok/{lesson['chapter']}/{lesson['verse_start']}",
            "source_note": "Selected verses are fetched and checked individually before SEO generation.",
        }
    else:
        raise ValueError("शिव पुराण के लिए पूरा पाठ या प्रसंग-संकेत सुरक्षित नहीं मिला।")
    lesson["user_source_text"] = source_text
    lesson["user_source_text_limit"] = 20000

    youtube = live.get_youtube_service()
    try:
        research_context = live.research_youtube_topic(youtube, programme, lesson)
        print("YouTube SEO keyword research completed:", json.dumps(research_context, ensure_ascii=False))
    except Exception as error:
        research_context = []
        print("YouTube keyword research unavailable; continuing with the pasted lesson:", str(error))

    # Reuse the exact SEO title and thumbnail already approved in this Preview.
    # For the verse-only Gita 4.36 request, use verified scripture data and skip AI.
    selected_title = os.getenv("STUDIO_SELECTED_TITLE", "").strip()
    saved_options = manifest.get("title_options") or request.get("title_options") or []
    if len(saved_options) != 3 or selected_title not in saved_options:
        raise RuntimeError("Dashboard का चुना हुआ Title इस Preview के तीन विकल्पों में नहीं है; नया Preview बनाएं।")

    save_request_status(
        request_id,
        "assets_ready",
        "Thumbnail, SEO Title और Tiny Title तैयार हैं; अब Description बनाया जा रहा है।",
    )
    description = None
    tags = None
    last_description_error = None
    for description_attempt in range(1, 4):
        save_request_status(
            request_id,
            "description_generating",
            f"Description तैयार करने का प्रयास {description_attempt}/3 चल रहा है।",
            description_attempt,
        )
        try:
            if programme == "bhagavadgita" and not source_text:
                verified_verses = live.fetch_gita_verse_source(
                    lesson["chapter"], lesson["verse_start"], lesson["verse_end"]
                )
                if len(verified_verses) != 1 or verified_verses[0].get("verse") != 36 or lesson["chapter"] != 4:
                    raise RuntimeError("इस सुरक्षित पुनः उपयोग मार्ग में केवल सत्यापित गीता 4.36 स्वीकार है।")
                reference_meanings = verified_verses[0].get("hindi_reference_meanings", [])
                if not reference_meanings:
                    raise RuntimeError("गीता 4.36 का प्रमाणित हिंदी भावार्थ स्रोत से नहीं मिला।")
                source_meaning = str(reference_meanings[0].get("meaning", "")).strip()
                if not source_meaning:
                    raise RuntimeError("गीता 4.36 का प्रमाणित हिंदी भावार्थ खाली है।")
        
                hindi_description = (
                    "हिंदी विवरण:\n"
                    "क्या ज्ञान प्राप्त होने पर अत्यंत पापी व्यक्ति भी पाप-बन्धन से पार हो सकता है? "
                    "श्रीमद्भगवद्गीता के अध्याय 4, श्लोक 36 में भगवान श्रीकृष्ण अर्जुन को ज्ञान की महिमा समझाते हैं। "
                    "इस श्लोक में ज्ञान की तुलना ऐसी नौका से की गई है जो मनुष्य को पापरूपी कठिन सागर से पार करा सकती है।\n\n"
                    "श्लोक का प्रमाणित हिंदी संदर्भ-भावार्थ: " + source_meaning + "\n\n"
                    "इसका संदेश निराशा नहीं, बल्कि सही ज्ञान, विवेक और आत्मबोध की परिवर्तनकारी शक्ति है। "
                    "मनुष्य से भूलें और अनुचित कर्म हो सकते हैं, परंतु सच्चा ज्ञान उसे अपने कर्मों को समझने, "
                    "अज्ञान से बाहर आने और जीवन की दिशा बदलने का मार्ग दिखाता है। यहाँ ज्ञान का अर्थ केवल सूचना "
                    "या पुस्तकीय जानकारी नहीं, बल्कि सत्य को समझना और उस समझ के अनुसार अपने आचरण को शुद्ध करना है। "
                    "जैसे नाव विशाल जलराशि को पार करने में सहायक होती है, वैसे ही आत्मज्ञान मनुष्य को उसके "
                    "भूतकाल के दोषों और अज्ञान से ऊपर उठने की प्रेरणा देता है।\n\n"
                    "इस श्लोक को अपने जीवन से जोड़कर समझिए: गलती को स्वीकार करना, विवेकपूर्ण निर्णय लेना, "
                    "सत्कर्म अपनाना और ज्ञान के मार्ग पर आगे बढ़ना ही वास्तविक परिवर्तन की शुरुआत है। "
                    "श्लोक 4.36 हमें आशा, उत्तरदायित्व और आत्म-सुधार का संदेश देता है। "
                    "यह शिक्षा बताती है कि अतीत की पहचान व्यक्ति की अंतिम पहचान नहीं है। "
                    "ज्ञान के साथ विनम्रता, अभ्यास और सही कर्म भी आवश्यक हैं। "
                    "जब समझ व्यवहार में उतरती है, तभी जीवन में वास्तविक और स्थायी परिवर्तन दिखाई देता है। "
                    "इसीलिए इस श्लोक का अध्ययन आत्मचिंतन और सदाचार की प्रेरणा देता है।"
                )
                english_description = (
                    "English Description:\n"
                    "Can even a person burdened with serious past wrongdoing cross beyond sin through true knowledge? "
                    "In Bhagavad Gita, Chapter 4, Verse 36, Lord Krishna explains the transforming power of spiritual "
                    "knowledge to Arjuna. The verse compares knowledge to a boat that can carry a person across an "
                    "ocean of sin, just as a boat helps someone cross a vast body of water.\n\n"
                    "The teaching is not an invitation to ignore responsibility. It offers hope while pointing toward "
                    "understanding, discernment and inner transformation. Human beings may make mistakes and perform "
                    "wrong actions, but genuine knowledge helps them recognise the roots of their conduct, move beyond "
                    "ignorance and choose a wiser direction. Knowledge here is more than collecting information or "
                    "memorising words. It means understanding truth and allowing that understanding to purify one's "
                    "choices and behaviour.\n\n"
                    "Just as a boat provides a way across difficult waters, spiritual wisdom gives a person a path "
                    "beyond the burden of past errors. The verse encourages honest self-reflection, acceptance of "
                    "responsibility, thoughtful decisions and a renewed commitment to righteous action. Its central "
                    "message is that no one should surrender to despair: with sincere understanding and a change in "
                    "conduct, a new direction is possible. This explanation focuses only on Bhagavad Gita 4.36. "
                    "The verse therefore joins hope with personal responsibility. It does not say that actions have no "
                    "consequences; rather, it highlights the capacity of genuine wisdom to transform understanding "
                    "and future choices. Studying this teaching can encourage humility, steady practice, ethical conduct "
                    "and a sincere effort to live by what one has understood. Knowledge becomes meaningful when it "
                    "is reflected in everyday decisions, relationships and actions."
                )
                description = (
                    hindi_description + "\n\n" + english_description
                    + "\n\n#BhagavadGita #GitaShlok36 #Gyan #SpiritualWisdom #MahantRajeshKumarTiwari"
                    + f"\n\nप्रस्तुति / Presented by: {live.AUTHOR}"
                    + f"\n{live.CHANNEL_NAME}"
                    + f"\nवेबसाइट / Website: {live.WEBSITE}"
                    + f"\nYouTube Channel: {live.CHANNEL_URL}"
                )
                if not (300 <= len(description.split()) <= 500) or len(description) > 5000:
                    raise RuntimeError("सत्यापित द्विभाषी Description निर्धारित शब्द/अक्षर सीमा में नहीं है।")
                tags = [
                    "भगवद्गीता", "भगवद्गीता अध्याय 4", "गीता श्लोक 36", "श्रीमद्भगवद्गीता 4.36",
                    "ज्ञान नौका", "ज्ञान से पापों का नाश", "ज्ञान योग", "आत्मज्ञान",
                    "पाप से मुक्ति", "श्रीकृष्ण उपदेश", "अर्जुन और श्रीकृष्ण",
                    "Bhagavad Gita", "Bhagavad Gita 4.36", "Bhagavad Gita Chapter 4",
                    "Gita verse 36", "power of knowledge", "spiritual wisdom",
                    "Jnana Yoga", "self knowledge", "Krishna teachings"
                ]
                print("Verified Gita 4.36 source loaded; approved SEO title/thumbnail reused; AI metadata generation skipped.")
            else:
                print("Generating Hindi/English SEO metadata from the supplied lesson…")
                generated_title, description, tags = live.generate_youtube_metadata(
                    programme, lesson, research_context=research_context
                )
                if not generated_title or not description or not tags:
                    raise RuntimeError("SEO generation returned incomplete metadata.")
        
            break
        except Exception as error:
            last_description_error = error
            print(
                f"DESCRIPTION_ATTEMPT_FAILED {description_attempt}/3: {type(error).__name__}: {error}",
                flush=True,
            )
            if description_attempt < 3:
                import time
                time.sleep(3)

    if not description or not tags:
        failure_message = (
            "Thumbnail, SEO Title और Tiny Title तैयार हैं, लेकिन Description अभी तैयार नहीं हो पाया है। "
            "आप इसी Preview से दोबारा प्रयास शुरू कर सकते हैं।"
        )
        save_request_status(
            request_id,
            "description_failed",
            failure_message + f" अंतिम त्रुटि: {last_description_error}",
            3,
        )
        raise RuntimeError(
            "DESCRIPTION_RETRY_EXHAUSTED: " + failure_message
            + f" अंतिम त्रुटि: {last_description_error}"
        )

    save_request_status(
        request_id,
        "description_ready",
        "Thumbnail, SEO Title, Tiny Title और Hindi/English Description तैयार हैं। अब YouTube Broadcast अपडेट किया जा रहा है।",
        3,
    )

    # User may select one of the three title candidates shown during preview.
    selected_title = os.getenv("STUDIO_SELECTED_TITLE", "").strip()
    saved_options = manifest.get("title_options") or request.get("title_options") or []
    if len(saved_options) != 3 or selected_title not in saved_options:
        raise RuntimeError("Dashboard का चुना हुआ Title इस Preview के तीन विकल्पों में नहीं है; नया Preview बनाएं।")
    title = selected_title
    if programme == "bhagavadgita":
        prefix = "BhagvadGita | "
        suffix = " | Mahant Rajesh Kumar Tiwari"
        if not title.startswith(prefix) or not title.endswith(suffix):
            raise RuntimeError("भगवद्गीता SEO Title का निश्चित Prefix/Suffix गलत है।")
        main_subject = title[len(prefix):-len(suffix)]
        if len(main_subject) > 57:
            raise RuntimeError("भगवद्गीता Main Subject 57 characters से अधिक है।")
    if len(title) > 100:
        raise RuntimeError("चुना हुआ SEO Title 100 characters से अधिक है।")
    if not title or len(title) > 100:
        raise RuntimeError("Final YouTube title is empty or exceeds 100 characters.")

    progress, progress_sha = live.get_progress()
    records = progress.setdefault("creator_studio_requests", {})
    record = records.get(request_id, {})
    marker = f"Creator Studio request: {request_id}"

    broadcast = None
    supplied_broadcast_value = optional("STUDIO_BROADCAST_ID")
    supplied_match = re.search(r"(?:[?&]v=|/live/|/video/)([A-Za-z0-9_-]{11})", supplied_broadcast_value)
    supplied_broadcast_id = supplied_match.group(1) if supplied_match else supplied_broadcast_value
    if supplied_broadcast_id and not re.fullmatch(r"[A-Za-z0-9_-]{11}", supplied_broadcast_id):
        raise ValueError("YouTube URL/ID से 11-अक्षर का Broadcast ID नहीं मिला।")
    broadcast_id = supplied_broadcast_id or (record.get("broadcast_id") if isinstance(record, dict) else None)
    if supplied_broadcast_id:
        # Mobile-first path: update only the exact upcoming broadcast supplied by the user.
        broadcast = live.get_broadcast_by_id(youtube, supplied_broadcast_id)
        if not broadcast:
            raise RuntimeError("दिया गया Mobile Broadcast ID आपके YouTube चैनल पर नहीं मिला।")
        lifecycle = broadcast.get("status", {}).get("lifeCycleStatus")
        # YouTube LiveBroadcast lifeCycleStatus has no "upcoming" value.
        # Only pre-live states are eligible for this safe Mobile Broadcast update.
        if lifecycle not in {"created", "ready"}:
            raise RuntimeError(
                f"यह Broadcast अभी सुरक्षित रूप से update नहीं किया जा सकता "
                f"(status: {lifecycle}); केवल created/ready स्थिति स्वीकार है।"
            )
        original_privacy = broadcast.get("status", {}).get("privacyStatus")
        existing_snippet = dict(broadcast.get("snippet", {}))
        scheduled_start = existing_snippet.get("scheduledStartTime")
        if not scheduled_start:
            raise RuntimeError("Mobile Broadcast में scheduledStartTime नहीं मिला; update रोक दिया गया।")
        # Use the date/time explicitly entered in Creator Studio and approved with
        # this thumbnail preview. The privacy status is deliberately not changed.
        description_with_marker = description.rstrip() + "\n\n" + marker
        updated_snippet = dict(existing_snippet)
        updated_snippet.update({
            "title": title,
            "description": description_with_marker,
            "scheduledStartTime": scheduled_time.isoformat(),
        })
        youtube.liveBroadcasts().update(
            part="snippet",
            body={"id": supplied_broadcast_id, "snippet": updated_snippet},
        ).execute()
        print(
            "Existing Mobile-created Broadcast metadata and scheduledStartTime updated "
            f"to {scheduled_time.isoformat()}; privacyStatus ({original_privacy}) left unchanged."
        )
    elif broadcast_id:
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

    # Only saved Studio language entries are updated. A rerun after adding a language
    # in Studio will detect that entry and fill its localized title and description.
    localization_result = apply_selected_localizations(
        youtube, broadcast_id, title, description
    )

    slot = {
        "key": programme,
        "privacyStatus": privacy,
        "playlist_id": playlist_id or None,
    }
    if slot["playlist_id"]:
        live.ensure_playlist_assignment(youtube, slot["playlist_id"], broadcast_id)

    records[request_id]["status"] = "scheduled_thumbnail_uploaded"
    records[request_id]["updated_at"] = datetime.now(live.TIMEZONE).isoformat()
    records[request_id]["seo"] = {
        "title": title,
        "description": description,
        "tags": tags,
        "localizations": localization_result,
    }
    progress["creator_studio_requests"] = records
    live.save_progress(progress, None)

    save_request_status(
        request_id,
        "completed",
        "Thumbnail, SEO Title, Tiny Title और Description सफलतापूर्वक तैयार; YouTube Broadcast अपडेट और Thumbnail upload पूरा।",
        3,
    )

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
