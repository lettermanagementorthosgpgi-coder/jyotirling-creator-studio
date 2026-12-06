import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import live_scheduler as live


def main():
    programme_input = os.environ["STUDIO_PROGRAMME"].strip()
    programme = "bhagavadgita" if programme_input == "bhagavad_gita" else "shivpuran"
    source_text = os.environ.get("STUDIO_TOPIC", "").strip()
    subject = os.environ.get("STUDIO_SUBJECT", "").strip()
    lesson = {
        "title": subject or ("भगवद्गीता" if programme == "bhagavadgita" else "शिव पुराण"),
        "prasang_details": "",
        "user_hook": "",
        "user_source_text": source_text,
        "user_source_text_limit": 20000,
        "user_chapter_reference": subject,
    }
    if programme == "bhagavadgita":
        chapter = int(os.environ["STUDIO_GITA_CHAPTER"])
        start = int(os.environ["STUDIO_GITA_VERSE_START"])
        end = int(os.environ["STUDIO_GITA_VERSE_END"])
        counts = [47,72,43,42,29,47,30,28,34,42,55,20,35,27,20,24,28,78]
        if not 1 <= chapter <= 18 or not 1 <= start <= end <= counts[chapter-1]:
            raise ValueError("भगवद्गीता अध्याय/श्लोक सीमा गलत है।")
        verse_range = live.format_gita_verse_range(start, end)
        lesson.update({
            "chapter": chapter, "verse_start": start, "verse_end": end,
            "verse_range": verse_range,
        })
        subject = f"अध्याय {chapter} | {verse_range}"
        lesson["title"] = subject
        lesson["prasang_details"] = subject
    else:
        if not source_text:
            raise ValueError("शिव पुराण के लिए पूरा पाठ या प्रसंग-संकेत दें।")
        if live.is_shiv_puran_reference(source_text):
            if not subject:
                raise ValueError("प्रसंग की ऑनलाइन खोज के लिए नीचे संहिता/खंड/अध्याय का संदर्भ भरें।")
            online_source = live.fetch_shiv_puran_reference(source_text, subject)
            lesson["prasang_details"] = source_text
            lesson["user_source_text"] = online_source["source_text"]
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
            lesson["user_source_text"] = source_text
            lesson["source_provenance"] = {
                "source_type": "user_supplied",
                "description": "Complete source text supplied by the user.",
            }
    title, description, tags = live.generate_youtube_metadata(programme, lesson)
    options = lesson.get("title_options", [])
    index = lesson.get("recommended_title_index", 0)
    if len(options) != 3:
        raise ValueError("AI ने तीन SEO Title विकल्प नहीं दिए।")
    hook = str(lesson.get("thumbnail_hook", "")).strip()
    if not hook or len(hook) > 30:
        raise ValueError("Tiny Subject 30 characters के भीतर नहीं है।")
    result = {
        "title": title,
        "title_options": options,
        "recommended_title_index": index,
        "recommended_title_reason": lesson.get("recommended_title_reason", ""),
        "thumbnail_hook": hook,
        "tiny_title_options": lesson.get("tiny_title_options", []),
        "recommended_tiny_title_index": lesson.get("recommended_tiny_title_index", 0),
        "recommended_tiny_title_reason": lesson.get("recommended_tiny_title_reason", ""),
        "description": description,
        "tags": tags,
        "chapter": lesson.get("chapter"),
        "verse_start": lesson.get("verse_start"),
        "verse_end": lesson.get("verse_end"),
    }
    output = ROOT / os.environ.get("STUDIO_METADATA_PATH", "studio/generated-thumbnails/metadata.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"AI metadata saved: {output}")


if __name__ == "__main__":
    main()
