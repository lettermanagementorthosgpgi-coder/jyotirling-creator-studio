"""Chapter-scoped live retrieval for online scripture sources.

No scripture PDFs are copied into this repository. Bhagavad Gita verse text is
retrieved by the existing VedicScriptures adapter in live_scheduler.py.
The current Shiv Purana online adapter retrieves one Sanskrit chapter at a time
from the Yuddha-khanda (Rudra-samhita 2.5) text hosted by Wisdomlib.
"""
from __future__ import annotations

from html.parser import HTMLParser
import re
import urllib.request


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


def _chapter_number(chapter: int | str | None, title: str) -> int:
    if chapter not in (None, ""):
        value = int(chapter)
    else:
        match = re.search(
            r"(?:अध्याय|अध्‍याय|chapter|adhyay)\s*[-:#]?\s*(\d{1,2})",
            title,
            flags=re.IGNORECASE,
        )
        if not match:
            raise ValueError("शिव पुराण के लिए अध्याय संख्या दें (जैसे Adhyay 17).")
        value = int(match.group(1))
    if not 1 <= value <= 59:
        raise ValueError("ऑनलाइन Yuddha-khanda स्रोत में अध्याय 1 से 59 तक मान्य हैं.")
    return value


def _is_yuddha_khanda(value: str) -> bool:
    value = re.sub(r"[\s_-]+", "", value).casefold()
    return any(token in value for token in (
        "5", "पंचम", "पञ्चम", "युद्धखण्ड", "युद्धखंड", "yuddha",
        "rudrasamhita5", "rudrasamhita(5)", "rudrasamhitapancham",
    ))


def fetch_shiv_puran_online(
    chapter: int | str | None,
    khanda_name: str,
    title: str = "",
    max_chars: int = 17000,
) -> dict:
    """Fetch and validate only the requested Sanskrit chapter from Yuddha-khanda.

    The page-id sequence for Book 2.5 is validated against chapters 15, 17,
    18 and 23. A mismatch or changed website layout fails closed.
    """
    if not _is_yuddha_khanda(khanda_name or title):
        raise RuntimeError(
            "अभी online source adapter शिव पुराण की रुद्रसंहिता के पंचम खंड "
            "(युद्धखण्ड) के लिए configured है. अन्य खंड के लिए कृपया सही मूल पाठ "
            "dashboard में paste करें; AI अनुमान से अध्याय नहीं बनाएगा."
        )

    chapter_number = _chapter_number(chapter, f"{khanda_name} {title}")
    # Wisdomlib's Book 2.5 chapter pages follow this verified page-id sequence.
    doc_id = 377654 + chapter_number
    source_url = (
        "https://www.wisdomlib.org/hinduism/book/shiva-purana-sanskrit/"
        f"d/doc{doc_id}.html"
    )
    request = urllib.request.Request(
        source_url,
        headers={"User-Agent": "JyotirlingCreatorStudio/1.0 (chapter-specific study reference)"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            html = response.read(2_000_000).decode("utf-8", errors="replace")
    except Exception as exc:
        raise RuntimeError(
            f"शिव पुराण का ऑनलाइन संस्कृत स्रोत उपलब्ध नहीं हुआ: {type(exc).__name__}: {exc}"
        ) from exc

    parser = _VisibleText()
    parser.feed(html)
    page_text = parser.text()
    expected_page = re.search(
        rf"Shiva-purana\s+Book\s+2\.5\s+Chapter\s+{chapter_number}\s+\(Sanskrit text\)",
        page_text,
        flags=re.IGNORECASE,
    )
    expected_section = re.search(
        r"parent:\s*Book\s+2\.5\s*-\s*Rudrasaṃhitā\s*\(5\):\s*Yuddhakhaṇḍa",
        page_text,
        flags=re.IGNORECASE,
    )
    if not expected_page or not expected_section:
        raise RuntimeError(
            "ऑनलाइन पृष्ठ का खंड/अध्याय मिलान सत्यापित नहीं हुआ. "
            "गलत स्रोत को शास्त्र-पाठ मानकर उपयोग नहीं किया जाएगा."
        )

    lines = [re.sub(r"\s+", " ", line).strip() for line in page_text.splitlines()]
    heading = f"Chapter {chapter_number}"
    try:
        start = next(i for i, line in enumerate(lines) if line == heading)
    except StopIteration as exc:
        raise RuntimeError("ऑनलाइन पृष्ठ पर अपेक्षित अध्याय शीर्षक नहीं मिला.") from exc

    verse_lines: list[str] = []
    speaker_lines: list[str] = []
    for line in lines[start + 1:]:
        if line.casefold().startswith("other editions"):
            break
        if not line or line in ("< Previous", "Next >", "[English text for this chapter is available]"):
            continue
        if line.startswith("parent:") or line.startswith("[") or "Analyze grammar" in line:
            continue
        if re.search(r"\|\|\s*\d+\s*\|\|", line):
            verse_lines.append(line)
        elif re.search(r"\b(?:uvāca|uvaca)\s*\|", line, flags=re.IGNORECASE):
            speaker_lines.append(line)

    if len(verse_lines) < 5:
        raise RuntimeError(
            f"अध्याय {chapter_number} के पर्याप्त संस्कृत श्लोक ऑनलाइन स्रोत से नहीं मिले."
        )

    selected = []
    speaker_index = 0
    for verse in verse_lines:
        if speaker_index < len(speaker_lines):
            speaker = speaker_lines[speaker_index]
            if not selected or selected[-1] != speaker:
                selected.append(speaker)
            speaker_index += 1
        selected.append(verse)

    source_text = "\n".join(selected)
    if len(source_text) > max_chars:
        cut = source_text.rfind("||", 0, max_chars)
        if cut < 1000:
            raise RuntimeError("अध्याय का ऑनलाइन पाठ निर्धारित सुरक्षित सीमा में फिट नहीं हुआ.")
        source_text = source_text[:cut + 2].rstrip()

    return {
        "status": "matched",
        "programme": "shiv_puran",
        "source_title": "Shiva Purana Sanskrit — Rudra-samhita (5), Yuddha-khanda",
        "chapter": chapter_number,
        "source_url": source_url,
        "source_text": source_text,
        "verse_markers_found": len(verse_lines),
        "source_note": (
            "Sanskrit source text for the requested chapter. Chapter numbering may "
            "vary between editions; do not treat a modern translation/commentary as "
            "the Sanskrit original."
        ),
    }
