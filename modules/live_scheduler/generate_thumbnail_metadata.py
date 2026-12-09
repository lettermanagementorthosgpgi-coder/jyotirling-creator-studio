import json
import os
import sys
from pathlib import Path
import re
import unicodedata
from pypdf import PdfReader
import io
import fitz
from PIL import Image
import pytesseract


def _normalise_scripture_text(value):
    value = unicodedata.normalize("NFKC", str(value or "")).lower()
    devanagari_digits = str.maketrans("०१२३४५६७८९", "0123456789")
    return re.sub(r"\s+", " ", value.translate(devanagari_digits))


def _needs_hindi_ocr(page_texts):
    sample = " ".join(page_texts[: min(len(page_texts), 30)])
    letters = [ch for ch in sample if ch.isalpha()]
    devanagari = sum("\u0900" <= ch <= "\u097f" for ch in letters)
    suspicious = sum("\u0180" <= ch <= "\u024f" or "\u1e00" <= ch <= "\u1eff" for ch in letters)
    ratio = devanagari / max(1, len(letters))
    print(f"Hindi text-layer quality: Devanagari ratio={ratio:.3f}; suspicious Latin-extended chars={suspicious}")
    return ratio < 0.72 or suspicious > max(30, len(letters) * 0.025)


def _ocr_hindi_pdf_pages(pdf_path):
    """Recover Hindi page text from rendered pages when the embedded PDF text map is corrupt."""
    print("Unreadable Hindi text layer detected; starting Hindi+English OCR for the Scripture PDF.")
    document = fitz.open(str(pdf_path))
    page_texts = []
    for index, page in enumerate(document):
        pix = page.get_pixmap(dpi=170, colorspace=fitz.csGRAY, alpha=False)
        image = Image.open(io.BytesIO(pix.tobytes("png")))
        text = pytesseract.image_to_string(image, lang="hin+eng", config="--psm 6")
        page_texts.append(text.strip())
        if (index + 1) % 50 == 0:
            print(f"Hindi OCR progress: {index + 1}/{len(document)} pages")
    document.close()
    print(f"Hindi OCR completed: {len(page_texts)} pages; extracted characters: {sum(len(x) for x in page_texts)}")
    return page_texts


def extract_shiv_puran_pdf_context(pdf_path, topic, chapter_reference, max_chars=20000):
    """Extract only pages relevant to the requested episode and section from the checked-out book."""
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"शिव पुराण की PDF repository checkout में नहीं मिली: {path}")
    reader = PdfReader(str(path))
    page_texts = []
    for page_number, page in enumerate(reader.pages):
        try:
            content = (page.extract_text() or "").strip()
        except Exception as exc:
            raise RuntimeError(f"PDF के पृष्ठ {page_number + 1} से पाठ नहीं निकला: {exc}") from exc
        page_texts.append(content)

    if not any(page_texts) or _needs_hindi_ocr(page_texts):
        page_texts = _ocr_hindi_pdf_pages(path)
    if not any(page_texts):
        raise RuntimeError("शिव पुराण PDF से OCR के बाद भी पाठ नहीं निकला; सही अध्याय की पुष्टि नहीं हो सकी।")

    topic_norm = _normalise_scripture_text(topic)
    ref_norm = _normalise_scripture_text(chapter_reference)
    topic_terms = [w for w in re.findall(r"[a-z0-9]+|[\u0900-\u097f]+", topic_norm) if len(w) >= 4]
    # Accept common Roman spellings used in user prompts and map them to the canonical Hindi name.
    hiranyaksha_spellings = ("hiranyaksha", "hiranyaksh", "hiranyaaksh", "hiranyaaksha", "hiranyākṣa")
    if any(spelling in topic_norm for spelling in hiranyaksha_spellings) or "हिरण्याक्ष" in topic_norm:
        topic_terms.extend(["हिरण्याक्ष"])
    # Keep a compact diagnostic so a failed match can be distinguished from an unreadable PDF.
    print(f"Shiv Purana PDF pages scanned: {len(page_texts)}; extracted characters: {sum(len(x) for x in page_texts)}")
    print(f"Episode search terms: {', '.join(sorted(set(topic_terms)))}")
    ref_terms = [w for w in re.findall(r"[a-z0-9]+|[\u0900-\u097f]+", ref_norm) if len(w) >= 2]
    section_terms = [w for w in ref_terms if not w.isdigit()]
    chapter_numbers = [w for w in ref_terms if w.isdigit()]

    scored = []
    for index, content in enumerate(page_texts):
        normal = _normalise_scripture_text(content)
        topic_hits = sum(1 for term in set(topic_terms) if term in normal)
        section_hits = sum(1 for term in set(section_terms) if term in normal)
        number_hits = sum(1 for number in chapter_numbers if re.search(rf"(?<!\d){re.escape(number)}(?!\d)", normal))
        # Prefer pages matching the episode; use the section reference to disambiguate.
        score = topic_hits * 5 + section_hits + number_hits * 2
        if topic_hits:
            scored.append((score, index))

    if not scored:
        nonempty = [(i + 1, _normalise_scripture_text(t)[:220]) for i, t in enumerate(page_texts) if t.strip()]
        sample = " | ".join(f"page {i}: {snippet}" for i, snippet in nonempty[:3])
        print(f"PDF text samples for diagnosis: {sample or 'NO EXTRACTED TEXT'}")
        raise RuntimeError(
            "दिए गए प्रसंग का नाम PDF के निकाले गए पाठ में नहीं मिला। "
            "PDF में searchable text मौजूद है या OCR की आवश्यकता है, यह ऊपर के diagnostic से जाँचें। "
            "गलत अध्याय का अनुमान लगाकर ऑनलाइन सामान्य सामग्री इस्तेमाल नहीं की जाएगी।"
        )

    selected = set()
    for _, index in sorted(scored, reverse=True)[:12]:
        selected.update(i for i in (index - 1, index, index + 1) if 0 <= i < len(page_texts))
    extracted = "\n\n".join(
        f"[PDF पृष्ठ {i + 1}]\n{page_texts[i]}" for i in sorted(selected) if page_texts[i]
    )
    if len(extracted) > max_chars:
        extracted = extracted[:max_chars]
    if len(extracted.strip()) < 500:
        raise RuntimeError("PDF से प्रसंग के लिए पर्याप्त पाठ नहीं निकला; गलत या अधूरे स्रोत पर SEO नहीं बनाया जाएगा।")
    return extracted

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
        pdf_path = os.environ.get("SHIV_PURAN_PDF_PATH", "").strip()
        if pdf_path:
            if not subject:
                raise ValueError("शिव पुराण की पुस्तक से सही अध्याय चुनने के लिए संहिता/खंड/अध्याय का संदर्भ आवश्यक है।")
            pdf_context = extract_shiv_puran_pdf_context(pdf_path, source_text, subject)
            lesson["prasang_details"] = f"उपयोगकर्ता का प्रसंग: {source_text}\nपुस्तक में दिया गया अध्याय-संदर्भ: {subject}"
            lesson["user_source_text"] = pdf_context
            lesson["source_provenance"] = {
                "source_type": "repository_pdf",
                "source_title": Path(pdf_path).name,
                "section_title": subject,
                "source_note": "प्रसंग से संबंधित पाठ निजी Scripture Storage repository की PDF से निकाला गया; ऑनलाइन स्रोत का fallback नहीं किया गया।",
            }
            live.log(f"शिव पुराण PDF से प्रसंग-संबंधित पाठ निकाला गया: {len(pdf_context)} अक्षर।")
        else:
            raise RuntimeError("SHIV_PURAN_PDF_PATH उपलब्ध नहीं है; स्थानीय पुस्तक के बिना शिव पुराण SEO generation रोकी गई।")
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
