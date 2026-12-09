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


def _ocr_page(document, page_index, dpi=170):
    page = document.load_page(page_index)
    pix = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False)
    image = Image.open(io.BytesIO(pix.tobytes("png")))
    return pytesseract.image_to_string(image, lang="hin+eng", config="--psm 6").strip()


def _chapter_number(reference):
    normal = _normalise_scripture_text(reference)
    numbers = re.findall(r"\d+", normal)
    if not numbers:
        raise RuntimeError("अध्याय संख्या संदर्भ में स्पष्ट नहीं है; उदाहरण: रुद्र संहिता, खंड 5, अध्याय 42।")
    return numbers[-1]


def _find_chapter_from_bookmarks(document, chapter_number):
    """Return the PDF page index only when the bookmark hierarchy identifies the requested chapter."""
    toc = document.get_toc()
    parents = []
    for level, title, page_number in toc:
        while parents and parents[-1][0] >= level:
            parents.pop()
        parents.append((level, _normalise_scripture_text(title)))
        joined = " ".join(item[1] for item in parents)
        title_norm = _normalise_scripture_text(title)
        has_chapter = (
            re.search(rf"(?:अध्याय|adhyay|chapter)\s*0*{re.escape(chapter_number)}(?!\d)", title_norm)
            or re.search(rf"(?<!\d)0*{re.escape(chapter_number)}(?!\d)", title_norm)
        )
        has_khand = ("खंड 5" in joined or "खण्ड 5" in joined or "khand 5" in joined or "khand-5" in joined)
        has_rudra = ("रुद्र संहिता" in joined or "rudra samhita" in joined or "rudra sanhita" in joined)
        if has_chapter and (has_khand or has_rudra):
            return max(0, int(page_number) - 1), f"PDF bookmark: {title}"
    return None, ""


def _find_chapter_page_from_contents(document, chapter_number, max_contents_pages=60):
    """OCR front matter only; tolerate TOC layouts where heading and page number occupy separate columns."""
    page_lines, all_text = [], []
    limit = min(len(document), max_contents_pages)
    print(f"अनुक्रमणिका खोज: शुरुआती अधिकतम {limit} पृष्ठ देखे जा रहे हैं।")
    for index in range(limit):
        page_text = _ocr_page(document, index, dpi=150)
        lines = [re.sub(r"\s+", " ", line).strip() for line in page_text.splitlines() if line.strip()]
        page_lines.append((index, lines))
        all_text.extend(lines)

    joined = _normalise_scripture_text(" ".join(all_text))
    has_rudra = any(term in joined for term in ("रुद्र", "rudra"))
    has_khand5 = any(term in joined for term in ("खंड 5", "खण्ड 5", "खंड-5", "खण्ड-5", "khand 5", "khand-5"))
    print(f"अनुक्रमणिका संकेत: Rudra={has_rudra}, Khand5={has_khand5}, OCR lines={len(all_text)}")

    number = re.escape(str(int(chapter_number)))
    explicit = re.compile(rf"(?:अध्याय|अध्?याय|adhyay|adhyaya|chapter)\s*[-.:]?\s*0*{number}(?!\d)", re.I)
    topic_terms = ("हिरण्याक्ष", "हिरण्याक्श", "hiranyaksh", "hiranyaksha")
    candidates = []
    for page_index, lines in page_lines:
        for line_index, line in enumerate(lines):
            normal = _normalise_scripture_text(line)
            match = explicit.search(normal)
            if match:
                candidates.append((page_index, line_index, lines, "explicit chapter label"))
            elif re.search(r"(?<!\d)0*" + number + r"(?!\d)", normal) and any(term in normal for term in topic_terms):
                candidates.append((page_index, line_index, lines, "chapter number + topic"))

    if has_rudra and has_khand5:
        for page_index, line_index, lines, reason in candidates:
            row_context = " ".join(lines[max(0, line_index - 2):min(len(lines), line_index + 3)])
            numbers = re.findall(r"(?<!\d)(\d{1,4})(?!\d)", _normalise_scripture_text(row_context))
            page_candidates = [int(value) for value in numbers if int(value) != int(chapter_number)]
            if page_candidates:
                printed_page = page_candidates[-1]
                if printed_page > 0:
                    print(f"अनुक्रमणिका में अध्याय {chapter_number} का संभावित मुद्रित पृष्ठ {printed_page} मिला (PDF front page {page_index + 1}; {reason})।")
                    print("अनुक्रमणिका पंक्ति:", row_context[:500])
                    return printed_page

    evidence = []
    for page_index, lines in page_lines:
        for line_index, line in enumerate(lines):
            normal = _normalise_scripture_text(line)
            if re.search(r"(?<!\d)0*" + number + r"(?!\d)", normal):
                evidence.append(f"PDF {page_index + 1}: " + " | ".join(lines[max(0, line_index-1):line_index+2]))
    if evidence:
        print("अध्याय संख्या से मिलती अनुक्रमणिका OCR पंक्तियाँ:")
        for item in evidence[:20]:
            print(item[:600])
    raise RuntimeError(
        f"शुरुआती {limit} पृष्ठों की अनुक्रमणिका में रुद्र संहिता, खंड 5, अध्याय {chapter_number} "
        "का मुद्रित पृष्ठ विश्वसनीय रूप से नहीं मिला। पूरी पुस्तक OCR नहीं की गई; "
        "लॉग में संभावित OCR पंक्तियाँ दी गई हैं।"
    )

def _locate_chapter_start(document, chapter_number, printed_page=None):
    """Probe a narrow page window around the index entry; never OCR the whole book."""
    if printed_page is None:
        raise RuntimeError(
            f"शुरुआती अनुक्रमणिका में अध्याय {chapter_number} का पृष्ठ नंबर नहीं मिला। "
            "पूरी पुस्तक OCR करने के बजाय प्रक्रिया रोकी गई है।"
        )
    center = printed_page - 1
    candidates = []
    for distance in range(0, 16):
        offsets = [0] if distance == 0 else [-distance, distance]
        for offset in offsets:
            candidate = center + offset
            if 0 <= candidate < len(document) and candidate not in candidates:
                candidates.append(candidate)
    pattern = re.compile(rf"(?:अध्याय|adhyay|chapter)\s*0*{re.escape(chapter_number)}(?!\d)", re.I)
    for page_index in candidates:
        text = _ocr_page(document, page_index, dpi=180)
        normal = _normalise_scripture_text(text)
        if pattern.search(normal):
            print(f"अध्याय {chapter_number} का वास्तविक PDF पृष्ठ मिला: {page_index + 1}")
            return page_index, text
    raise RuntimeError(
        f"अनुक्रमणिका ने मुद्रित पृष्ठ {printed_page} बताया, लेकिन उसके आसपास के 31 PDF पृष्ठों में "
        f"अध्याय {chapter_number} का शीर्षक सत्यापित नहीं हुआ। गलत अध्याय लेने के बजाय प्रक्रिया रोकी गई है।"
    )


def extract_shiv_puran_pdf_context(pdf_path, topic, chapter_reference, max_chars=20000):
    """Find the exact Khand/Adhyay from bookmarks or the front-matter index, then OCR only that chapter."""
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"शिव पुराण की PDF repository checkout में नहीं मिली: {path}")
    document = fitz.open(str(path))
    try:
        chapter_number = _chapter_number(chapter_reference)
        manual_start = os.environ.get("SHIV_PURAN_PDF_START_PAGE", "").strip()
        manual_end = os.environ.get("SHIV_PURAN_PDF_END_PAGE", "").strip()
        if bool(manual_start) != bool(manual_end):
            raise ValueError("PDF के प्रारंभ और अंतिम दोनों पृष्ठ भरें, या दोनों खाली छोड़ें।")
        if manual_start and manual_end:
            start_page_number, end_page_number = int(manual_start), int(manual_end)
            if start_page_number < 1 or end_page_number < start_page_number or end_page_number > len(document):
                raise ValueError(f"PDF पृष्ठ सीमा अमान्य है। इस PDF में कुल {len(document)} पृष्ठ हैं।")
            page_texts = []
            print(f"उपयोगकर्ता द्वारा दी गई PDF सीमा पढ़ी जा रही है: पृष्ठ {start_page_number} से {end_page_number} (दोनों शामिल)।")
            for page_number in range(start_page_number, end_page_number + 1):
                page_text = _ocr_page(document, page_number - 1, dpi=180)
                if page_text:
                    page_texts.append((page_number - 1, page_text))
            extracted = "\\n\\n".join(f"[PDF पृष्ठ {index + 1}]\\n{text}" for index, text in page_texts)
            if len(extracted.strip()) < 300:
                raise RuntimeError("दी गई PDF पृष्ठ सीमा से पर्याप्त पाठ नहीं निकला। पृष्ठ संख्या जाँचें।")
            print(f"Manual PDF range complete: {start_page_number}-{end_page_number}; OCR अक्षर {len(extracted)}।")
            return extracted[:max_chars]
        bookmark_page, bookmark_source = _find_chapter_from_bookmarks(document, chapter_number)
        if bookmark_page is not None:
            start_page = bookmark_page
            first_text = _ocr_page(document, start_page, dpi=180)
            print(f"अध्याय {chapter_number} का स्थान bookmarks से मिला: PDF पृष्ठ {start_page + 1} ({bookmark_source})")
        else:
            printed_page = _find_chapter_page_from_contents(document, chapter_number)
            start_page, first_text = _locate_chapter_start(document, chapter_number, printed_page)

        # OCR forward from the verified chapter heading only. Stop at the next chapter heading.
        page_texts = [(start_page, first_text)]
        next_chapter = re.compile(r"(?:अध्याय|adhyay|chapter)\s*0*(\d{1,3})(?!\d)", re.I)
        for page_index in range(start_page + 1, min(len(document), start_page + 16)):
            text = _ocr_page(document, page_index, dpi=180)
            normal = _normalise_scripture_text(text)
            chapter_markers = [int(value) for value in next_chapter.findall(normal)]
            if any(value != int(chapter_number) for value in chapter_markers):
                print(f"अगले अध्याय का संकेत PDF पृष्ठ {page_index + 1} पर मिला; वहीं OCR रोक दिया।")
                break
            page_texts.append((page_index, text))
            if sum(len(item[1]) for item in page_texts) >= max_chars:
                break

        extracted = "\n\n".join(f"[PDF पृष्ठ {index + 1}]\n{text}" for index, text in page_texts if text)
        if len(extracted.strip()) < 300:
            raise RuntimeError("अध्याय का स्थान मिला, लेकिन उससे पर्याप्त पाठ नहीं निकला।")
        print(
            f"सत्यापित अध्याय {chapter_number}: PDF पृष्ठ {start_page + 1} से "
            f"{page_texts[-1][0] + 1}; OCR अक्षर {len(extracted)}।"
        )
        return extracted[:max_chars]
    finally:
        document.close()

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
