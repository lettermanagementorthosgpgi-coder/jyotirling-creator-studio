"""Online, chapter-specific Shiva Purana retrieval.

Retrieval includes a verified English fallback for temporary Sanskrit-page access blocks.

The user supplies the khanda/samhita and adhyaya. This module resolves the
chapter URL from the live Wisdomlib Sanskrit index (no hard-coded page IDs),
validates the selected parent section and chapter number, then retrieves the
linked English translation when available for accurate Hindi SEO research.

The online edition is explicitly identified in the returned provenance because
Shiva Purana editions differ in their section and chapter numbering.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re
import unicodedata
import urllib.error
import urllib.request
from urllib.parse import urljoin

INDEX_URL = "https://www.wisdomlib.org/hinduism/book/shiva-purana-sanskrit"
ENGLISH_INDEX_URL = "https://www.wisdomlib.org/hinduism/book/shiva-purana-english"


class _VisibleText(HTMLParser):
    BLOCK_TAGS = {
        "br", "p", "div", "li", "h1", "h2", "h3", "h4", "section",
        "article", "tr", "td", "th", "blockquote",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in ("script", "style", "noscript"):
            self.hidden_depth += 1
        elif tag in self.BLOCK_TAGS and not self.hidden_depth:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript") and self.hidden_depth:
            self.hidden_depth -= 1
        elif tag in self.BLOCK_TAGS and not self.hidden_depth:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.hidden_depth and data.strip():
            self.parts.append(data.strip())

    def text(self) -> str:
        return re.sub(r"[ \t]+", " ", "\n".join(self.parts)).strip()


class _LinkCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[dict[str, str]] = []
        self._active: dict[str, str] | None = None

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag == "a":
            values = dict(attrs)
            href = values.get("href", "")
            if href:
                self._active = {"href": href, "text": ""}

    def handle_data(self, data: str) -> None:
        if self._active is not None:
            self._active["text"] += data

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._active is not None:
            self._active["text"] = re.sub(r"\s+", " ", self._active["text"]).strip()
            self.links.append(self._active)
            self._active = None


def _get(url: str, limit: int = 2_500_000) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "JyotirlingCreatorStudio/1.0 (scripture chapter research)"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=35) as response:
        return response.read(limit).decode("utf-8", errors="replace")


def _normalise(value: str) -> str:
    # NFKD decomposition strips virama/nukta from Devanagari and corrupts
    # words such as युद्धखण्ड. Preserve Indic code points; de-accent Latin
    # transliteration only so Yuddhakhaṇḍa still matches its index labels.
    result: list[str] = []
    for char in (value or "").casefold():
        if "\u0900" <= char <= "\u097f":
            result.append(char)
            continue
        decomposed = unicodedata.normalize("NFKD", char)
        result.extend(
            part for part in decomposed
            if not unicodedata.combining(part)
        )
    text = "".join(result)
    text = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def _canonical_section_label(value: str) -> str:
    """Canonicalise common Roman transliteration variants used in section labels.

    Both *samhita* and *sanhita* are accepted.  The user's spelling
    *Shatrudra* is treated as an alias of *Shatarudra* for this section only.
    """
    text = _normalise(value).replace(" ", "")
    # Keep this shared normalisation in the source module so the isolated
    # scripture-source test workflow exercises these spelling variants.
    text = text.replace("sanhita", "samhita")
    text = text.replace("shatrudra", "shatarudra")
    return text


def _chapter_number(chapter: int | str | None, title: str) -> int:
    if chapter not in (None, ""):
        value = int(chapter)
    else:
        match = re.search(
            r"(?:अध्याय|अध्‍याय|chapter|adhyay)\s*[-:#]?\s*(\d{1,3})",
            title,
            flags=re.IGNORECASE,
        )
        if not match:
            raise ValueError("शिव पुराण का अध्याय क्रमांक भी दें (उदाहरण: अध्याय 17).")
        value = int(match.group(1))
    if not 1 <= value <= 500:
        raise ValueError("शिव पुराण अध्याय क्रमांक मान्य सीमा 1–500 में होना चाहिए.")
    return value


def _section_kind(value: str) -> str | None:
    text = _normalise(value)

    # Specific khanda/samhita names first.
    if "युद्ध" in text or "yuddha" in text:
        return "yuddha"
    if "सृष्टि" in text or any(x in text for x in ("srishti", "srsti", "sristi")):
        return "srishti"
    if "सती" in text or "sati" in text:
        return "sati"
    if "पार्वती" in text or "parvati" in text:
        return "parvati"
    if "कुमार" in text or "kumara" in text:
        return "kumara"
    if (
        "शतरुद्र" in text
        or any(x in text for x in ("shatarudra", "shatrudra", "satarudra"))
    ):
        return "shatarudra"
    if "कोटिरुद्र" in text or "kotirudra" in text:
        return "kotirudra"
    if "उमा" in text or "umasamhita" in text or re.search(r"\buma\b", text):
        return "uma"
    if "कैलास" in text or "कैलाश" in text or "kailasa" in text or "kailasha" in text:
        return "kailasa"
    if "पूर्व" in text or "purvabhaga" in text or "purvabhag" in text:
        return "vayaviya_purva"
    if "उत्तर" in text or "uttarabhaga" in text or "uttarabhag" in text:
        return "vayaviya_uttara"
    if any(x in text for x in ("विद्येश्वर", "विश्वेश्वर", "vidyeshvara", "visvesvara", "vishvesvara", "vishveshvara")):
        return "vishveshvara"

    # Accept the user's natural reference form, e.g. "रुद्र संहिता खंड 5 अध्याय 36".
    # The standard five-part Rudra Samhita maps its fifth khanda to Yuddha Khanda.
    numbered_khanda = re.search(
        r"(?:रुद्र\s*संहिता|\brudra\s*(?:samhita|sanhita)\b|\brudrasamhita\b)"
        r".{0,35}?(?:खंड|खण्ड|khand|khanda)?\s*([1-5])\b",
        text,
    )
    if numbered_khanda:
        return {
            "1": "srishti",
            "2": "sati",
            "3": "parvati",
            "4": "kumara",
            "5": "yuddha",
        }[numbered_khanda.group(1)]

    # Some users specify a numbered online Rudra-samhita sub-book.
    numbered = re.search(r"\brudrasamhita\s+2\s+([1-5])\b", text)
    if numbered:
        return {
            "1": "srishti",
            "2": "sati",
            "3": "parvati",
            "4": "kumara",
            "5": "yuddha",
        }[numbered.group(1)]

    if "रुद्र" in text or "rudra" in text:
        if any(x in text for x in ("प्रथम", "पहला", "first")) or re.search(r"\brudrasamhita\s+1\b", text):
            return "srishti"
        if any(x in text for x in ("द्वितीय", "दूसरा", "second")):
            return "sati"
        if any(x in text for x in ("तृतीय", "तीसरा", "third")):
            return "parvati"
        if any(x in text for x in ("चतुर्थ", "चौथा", "fourth")):
            return "kumara"
        if any(x in text for x in ("पंचम", "पञ्चम", "पांचवां", "पाँचवां", "fifth")):
            return "yuddha"
    return None

SECTION_MARKERS = {
    "vishveshvara": ("visvesvarasamhita", "vishvesvarasamhita", "vishveshvarasamhita"),
    "srishti": ("sristikhanda", "srstikhanda", "srishtikhanda"),
    "sati": ("satikhand", "satikha"),
    "parvati": ("parvatikhanda", "parvatikha"),
    "kumara": ("kumarakhanda", "kumarakha"),
    "yuddha": ("yuddhakhanda", "yuddhakha"),
    "shatarudra": ("shatarudrasamhita", "satarudrasamhita"),
    "kotirudra": ("kotirudrasamhita",),
    "uma": ("umasamhita",),
    "kailasa": ("kailas samhita", "kailasasamhita"),
    "vayaviya_purva": ("vayaviyasamhita 1", "purvabhaga", "purvabhag"),
    "vayaviya_uttara": ("vayaviyasamhita 2", "uttarabhaga", "uttarabhag"),
}


def _has_section_marker(label: str, kind: str) -> bool:
    # Apply the same aliases to the selected input and the online index label,
    # so both "Samhita" and "Sanhita" resolve consistently for every section.
    normal = _canonical_section_label(label)
    for marker in SECTION_MARKERS[kind]:
        if _canonical_section_label(marker) in normal:
            return True
    return False


def _parent_section_label(page_html: str, section_kind: str) -> str:
    """Read the parent section from its link; visible-text flattening splits 'parent:' from the link."""
    parser = _LinkCollector()
    parser.feed(page_html)
    return next(
        (item["text"] for item in parser.links
         if _has_section_marker(item["text"], section_kind)),
        "",
    )


def _resolve_chapter_url(index_html: str, section_kind: str, chapter_number: int) -> tuple[str, str]:
    parser = _LinkCollector()
    parser.feed(index_html)
    links = parser.links

    selected_section = None
    section_index = -1
    for index, item in enumerate(links):
        label = item["text"]
        if _has_section_marker(label, section_kind):
            selected_section = label
            section_index = index
            break
    if selected_section is None:
        raise RuntimeError(
            "ऑनलाइन index में दिया गया संहिता/खंड नहीं मिला. खंड का नाम संस्करण के अनुसार पूरा लिखें."
        )

    for item in links[section_index + 1:]:
        label = item["text"]
        # Chapter links live after the section link and before the next Book/Section link.
        if re.match(r"^(?:book|section)\s+\d", _normalise(label)):
            break
        # Wisdomlib links may include a title, e.g. "Chapter 38 - Kali fights".
        match = re.match(r"^chapter\s+(\d+)\b", _normalise(label))
        if match and int(match.group(1)) == chapter_number:
            return urljoin(INDEX_URL, item["href"]), selected_section

    raise RuntimeError(
        f"{selected_section} में अध्याय {chapter_number} का URL online index में नहीं मिला."
    )


def _fetch_english_fallback(section_kind: str, chapter_number: int, max_chars: int) -> dict:
    """Use the same edition's English chapter page when Sanskrit pages return HTTP 403."""
    index_html = _get(ENGLISH_INDEX_URL)
    chapter_url, section_title = _resolve_chapter_url(
        index_html, section_kind, chapter_number
    )
    english_html = _get(chapter_url)
    parser = _VisibleText()
    parser.feed(english_html)
    lines = [re.sub(r"\s+", " ", line).strip() for line in parser.text().splitlines()]
    title_index = next(
        (i for i, line in enumerate(lines)
         if re.match(rf"^Chapter\s+{chapter_number}\s*[-–—]", line, flags=re.IGNORECASE)),
        None,
    )
    if title_index is None:
        raise RuntimeError("English fallback page does not show the requested chapter heading")
    parent_section = _parent_section_label(english_html, section_kind)
    if not parent_section:
        raise RuntimeError("English fallback page's parent section does not match the selected khanda")
    end_index = next(
        (i for i in range(title_index + 1, len(lines))
         if lines[i].casefold().startswith("footnotes and references")),
        len(lines),
    )
    body_lines = [line for line in lines[title_index:end_index] if line]
    source_text = "\n".join(body_lines)[:max_chars]
    if len(source_text.strip()) < 400:
        raise RuntimeError("English fallback chapter text is too short or incomplete")
    return {
        "status": "matched",
        "programme": "shiv_puran",
        "source_edition": "Wisdomlib digital Shiva Purana English edition; J. L. Shastri translation (1950)",
        "source_title": lines[title_index],
        "section_title": section_title,
        "chapter": chapter_number,
        "source_url": chapter_url,
        "translation_url": chapter_url,
        "source_language": "English translation (J. L. Shastri)",
        "source_text": "Verified English chapter text (fallback because Sanskrit page returned HTTP 403):\n" + source_text,
        "sanskrit_verse_count": 0,
        "source_note": (
            "Use this verified chapter's events and order only. Write an original Hindi explanation; "
            "do not reproduce the English translation. Sanskrit page retrieval was blocked, so "
            "this source contains the linked English edition only. Numbering may differ by edition."
        ),
    }


def fetch_shiv_puran_online(
    chapter: int | str | None,
    khanda_name: str,
    title: str = "",
    max_chars: int = 15000,
) -> dict:
    """Resolve and retrieve precisely one chapter, failing closed on mismatch."""
    chapter_number = _chapter_number(chapter, f"{khanda_name} {title}")
    section_kind = _section_kind(f"{khanda_name} {title}")
    if not section_kind:
        raise RuntimeError(
            "शिव पुराण का खंड/संहिता स्पष्ट नहीं है. कृपया रुद्र संहिता का खंड "
            "या संबंधित संहिता का पूरा नाम दें."
        )

    try:
        index_html = _get(INDEX_URL)
        chapter_url, section_title = _resolve_chapter_url(
            index_html, section_kind, chapter_number
        )
        sanskrit_html = _get(chapter_url)
    except urllib.error.HTTPError as exc:
        if exc.code != 403:
            raise RuntimeError(
                f"शिव पुराण का ऑनलाइन अध्याय प्राप्त नहीं हुआ: {type(exc).__name__}: {exc}"
            ) from exc
        try:
            print("Sanskrit chapter returned HTTP 403; trying the matching English chapter page.")
            return _fetch_english_fallback(section_kind, chapter_number, max_chars)
        except Exception as fallback_exc:
            raise RuntimeError(
                "शिव पुराण का संस्कृत पृष्ठ HTTP 403 से अवरुद्ध है और सत्यापित English fallback भी उपलब्ध नहीं हुआ: "
                f"{type(fallback_exc).__name__}: {fallback_exc}"
            ) from fallback_exc
    except Exception as exc:
        raise RuntimeError(
            f"शिव पुराण का ऑनलाइन अध्याय प्राप्त नहीं हुआ: {type(exc).__name__}: {exc}"
        ) from exc

    text_parser = _VisibleText()
    text_parser.feed(sanskrit_html)
    page_text = text_parser.text()
    lines = [re.sub(r"\s+", " ", line).strip() for line in page_text.splitlines()]
    header = " ".join(lines[:55])
    page_heading = re.search(
        rf"Shiva-purana\s+Book\s+[\d.]+\s+Chapter\s+{chapter_number}\s+\(Sanskrit text\)",
        header,
        flags=re.IGNORECASE,
    )
    parent_section = _parent_section_label(sanskrit_html, section_kind)
    if not page_heading or not parent_section:
        raise RuntimeError(
            "वेबसाइट के पृष्ठ पर अपेक्षित अध्याय संख्या/खंड का सत्यापन नहीं हुआ."
        )
    if not _has_section_marker(parent_section, section_kind):
        raise RuntimeError(
            "ऑनलाइन पृष्ठ का parent खंड आपके चुने हुए खंड से मेल नहीं खाता; SEO रोक दिया गया."
        )

    links = _LinkCollector()
    links.feed(sanskrit_html)
    translation_url = None
    for item in links.links:
        if "english text for this chapter is available" in _normalise(item["text"]):
            translation_url = urljoin(chapter_url, item["href"])
            break

    chapter_heading = next(
        (line for line in lines if line == f"Chapter {chapter_number}"), None
    )
    if not chapter_heading:
        raise RuntimeError("सत्यापित ऑनलाइन पृष्ठ पर अध्याय शीर्षक नहीं मिला.")

    sanskrit_verses = [
        line for line in lines
        if re.search(r"\|\|\s*\d+\s*\|\|", line)
    ]
    if len(sanskrit_verses) < 3:
        raise RuntimeError(
            "ऑनलाइन संस्कृत पृष्ठ से पर्याप्त क्रमांकित श्लोक नहीं मिले."
        )

    # Keep a useful original-text excerpt while reserving most of the context budget
    # for the complete chapter translation, which is needed to locate the episode.
    sanskrit_excerpt = []
    sanskrit_budget = min(4000, max_chars // 3)
    for verse_line in sanskrit_verses:
        candidate = "\n".join(sanskrit_excerpt + [verse_line])
        if len(candidate) > sanskrit_budget:
            break
        sanskrit_excerpt.append(verse_line)
    sanskrit_text = "\n".join(sanskrit_excerpt or sanskrit_verses[:1])
    source_text = "Verified Sanskrit text:\n" + sanskrit_text
    chapter_title = f"Chapter {chapter_number}"
    source_language = "Sanskrit (IAST)"

    # Retrieve the edition's linked English translation to help the AI produce
    # an accurate Hindi episode summary. It must not be copied as a translation.
    if translation_url:
        try:
            english_html = _get(translation_url)
            english_parser = _VisibleText()
            english_parser.feed(english_html)
            english_lines = [
                re.sub(r"\s+", " ", line).strip()
                for line in english_parser.text().splitlines()
            ]
            title_index = next(
                (i for i, line in enumerate(english_lines)
                 if re.match(rf"^Chapter\s+{chapter_number}\s*[-–—]", line)),
                None,
            )
            if title_index is None:
                raise RuntimeError("linked English page does not show the expected chapter heading")
            end_index = next(
                (i for i in range(title_index + 1, len(english_lines))
                 if english_lines[i].casefold().startswith("footnotes and references")),
                len(english_lines),
            )
            english_body = "\n".join(x for x in english_lines[title_index:end_index] if x)
            if len(english_body) > 1200:
                translation_header = "\n\nEnglish translation:\n"
                available = max(0, max_chars - len(source_text) - len(translation_header))
                source_text += translation_header + english_body[:available]
                chapter_title = english_lines[title_index]
                source_language = "Sanskrit (IAST) plus linked English translation"
        except Exception as exc:
            # Sanskrit text still remains available; keep its provenance visible.
            print(f"Linked English translation unavailable: {type(exc).__name__}: {exc}")

    if len(source_text.strip()) < 400:
        raise RuntimeError("अध्याय का online source पाठ बहुत छोटा/अपूर्ण है.")

    return {
        "status": "matched",
        "programme": "shiv_puran",
        "source_edition": "Wisdomlib digital Shiva Purana Sanskrit/English index; linked English chapter pages identify the J. L. Shastri (1950) translation where shown",
        "source_title": chapter_title,
        "section_title": section_title,
        "chapter": chapter_number,
        "source_url": chapter_url,
        "translation_url": translation_url,
        "source_language": source_language,
        "source_text": source_text,
        "sanskrit_verse_count": len(sanskrit_verses),
        "source_note": (
            "Use the chapter's events and order only. Write an original Hindi explanation; "
            "do not reproduce or closely translate the linked English translation. "
            "The Wisdomlib digital edition's numbering may differ from another printed edition."
        ),
    }
