"""Deterministic quality checks for SBV-derived Shorts."""
import re
from difflib import SequenceMatcher

DEPENDENT_OPENINGS = {"और", "लेकिन", "क्योंकि", "कि", "तो", "तथा", "अथवा", "यह भी सत्य है", "यह भी", "इस बात का", "जिसके कारण"}
DANGLING_ENDINGS = {"और", "लेकिन", "क्योंकि", "कि", "तो", "यदि", "अगर", "जब", "ताकि", "जिससे", "जिसका", "जिसकी", "जैसे", "अथवा"}
TRUNCATED_ENDINGS = re.compile(r"(?:रहेंग|होग|करेंग|जाएंग|मिलेंग|बनेंग|रखेंग|पाएंग)$")
OPENING_PUNCTUATION = (("(", ")"), ("[", "]"), ("{", "}"), ("“", "”"), ('"', '"'), ("‘", "’"))


def clip_text(cues, start, end):
    parts = [c["text"].strip() for c in cues if c["end"] > start and c["start"] < end and c["text"].strip()]
    return " ".join(parts).strip()


def _words(text):
    # Whitespace tokenization preserves Devanagari vowel marks and conjuncts.
    punctuation = "।,!?;:()[]{}“”\"‘’"
    return [token.strip(punctuation) for token in text.casefold().split()
            if token.strip(punctuation)]


def validate_clip_text(cues, start, end):
    """Return objective transcript-boundary issues; empty means pass."""
    text = clip_text(cues, start, end)
    issues = []
    if not text:
        return ["No transcript text exists inside the selected clip."]
    compact = re.sub(r"\s+", " ", text).strip()
    tokens = _words(compact)
    if not tokens:
        return ["Transcript contains no readable words."]
    opening_phrases = {" ".join(_words(x)) for x in DEPENDENT_OPENINGS}
    opening = " ".join(tokens[:4])
    if any(opening.startswith(phrase) for phrase in opening_phrases):
        issues.append("Opening appears context-dependent or begins with a conjunction.")
    last = tokens[-1]
    if last in DANGLING_ENDINGS:
        issues.append(f"Transcript ends with an unfinished connector: {last}.")
    if TRUNCATED_ENDINGS.search(last):
        issues.append(f"Transcript ends with a visibly truncated Hindi verb: {last}.")
    for left, right in OPENING_PUNCTUATION:
        if compact.count(left) > compact.count(right):
            issues.append(f"Transcript has an unclosed punctuation pair: {left}{right}.")
    if compact.endswith(("...", "…", "—", "-", ":")):
        issues.append("Transcript ends with an ellipsis, dash, or colon rather than a completed thought.")
    return issues


def find_near_duplicate_clips(candidates, cues, threshold=0.84):
    """Return candidate index pairs whose transcript bodies are near-identical."""
    normalized = []
    for item in candidates:
        body = " ".join(_words(clip_text(cues, item["start_seconds"], item["end_seconds"])))
        normalized.append(body)
    duplicates = []
    for i in range(len(normalized)):
        if len(normalized[i].split()) < 12:
            continue
        for j in range(i + 1, len(normalized)):
            if len(normalized[j].split()) < 12:
                continue
            if SequenceMatcher(None, normalized[i], normalized[j]).ratio() >= threshold:
                duplicates.append((i, j))
    return duplicates
