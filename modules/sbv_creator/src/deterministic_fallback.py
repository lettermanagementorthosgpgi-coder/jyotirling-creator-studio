"""Deterministic fallback for Shorts manifest generation when AI is unavailable.

This module never invents spoken words. It selects contiguous SBV cue ranges,
uses conservative punctuation-based sentence boundaries, and records that
human semantic review is required because no AI semantic understanding exists.
"""
import re
from .quality_gate import validate_clip_text, find_near_duplicate_clips

_END = re.compile(r"(?:[।.!?॥]|…|\\?)['\"”’)]*$")
_CONNECTOR_START = re.compile(r"^(?:और|लेकिन|क्योंकि|कि|तो|यदि|अगर|जब|तथा|अथवा)\\b")
_CONNECTOR_END = re.compile(r"(?:और|लेकिन|क्योंकि|कि|तो|यदि|अगर|जब|ताकि|जिससे|जिसका|जिसकी|जैसे)$")
_WORD = re.compile(r"[\\wँ-ॿ]+", re.UNICODE)
_HOOK_TERMS = ("क्यों", "कैसे", "क्या", "सत्य", "धर्म", "जीवन", "कर्तव्य", "मनुष्य", "भगवान", "शिव", "गीता", "ज्ञान", "भक्ति", "कर्म", "योग", "आत्मा", "मुक्ति", "प्रेम", "शांति", "समाधान")
_VALUE_TERMS = ("इसलिए", "अर्थात", "अर्थ", "कारण", "उदाहरण", "समझना", "सीख", "उपाय", "मार्ग", "चाहिए", "साधना", "अभ्यास", "कर्तव्य", "परिणाम", "लाभ", "हानि")


def _words(text):
    return _WORD.findall(text.casefold())


def _ends_sentence(text):
    return bool(_END.search(text.strip()))


def _clip_text(cues):
    return " ".join(c["text"].strip() for c in cues if c["text"].strip())


def _candidate_score(text, duration):
    words = _words(text)
    if not words:
        return 0.0
    low = text.casefold()
    score = 0.0
    # Transparent heuristics only: these are not semantic truth judgments.
    score += min(2.0, len(words) / 55.0)
    score += min(1.5, sum(1 for term in _HOOK_TERMS if term in low) * 0.18)
    score += min(2.0, sum(1 for term in _VALUE_TERMS if term in low) * 0.25)
    score += min(1.0, text.count("।") * 0.15 + text.count("?") * 0.2 + text.count("!") * 0.2)
    score += 1.0 if 65 <= duration <= 150 else 0.5
    score += 1.0 if len(words) >= 45 else 0.0
    return round(min(10.0, score), 2)


def build_fallback_manifest(cues, count=10, minimum=50, maximum=180):
    """Build conservative, rule-ranked Shorts. Returns (manifest, report).

    Important: this can verify timings, punctuation heuristics and exact source
    captions, but cannot understand spiritual meaning. Its report explicitly
    marks human review as mandatory.
    """
    if not cues:
        raise ValueError("No SBV cues available for deterministic fallback.")
    boundaries = [i for i, cue in enumerate(cues) if _ends_sentence(cue["text"])]
    if not boundaries:
        raise RuntimeError("No sentence-ending punctuation was found; fallback refuses to guess sentence boundaries.")

    candidates = []
    # Starts must be the first cue or immediately follow a sentence-ending cue.
    starts = [0] + [i + 1 for i in boundaries if i + 1 < len(cues)]
    for first in starts:
        for last in boundaries:
            if last < first:
                continue
            start, end = cues[first]["start"], cues[last]["end"]
            duration = end - start
            if duration < minimum:
                continue
            if duration > maximum:
                break
            clip = cues[first:last + 1]
            text = _clip_text(clip)
            if not text or _CONNECTOR_START.search(text.strip()) or _CONNECTOR_END.search(text.strip()):
                continue
            if validate_clip_text(clip, start, end):
                continue
            words = _words(text)
            if len(words) < 30:
                continue
            score = _candidate_score(text, duration)
            if score < 4.0:
                continue
            candidates.append({
                "start_seconds": round(start, 3),
                "end_seconds": round(end, 3),
                "title": " ".join(text.split())[:85].rstrip(" ,।.!?"),
                "description": "इस अंश में वक्ता द्वारा व्यक्त विचार और उसका संदेश प्रस्तुत है। कैप्शन मूल SBV से यथावत लिए गए हैं।",
                "subtitles": [
                    {"start_seconds": round(max(0, c["start"] - start), 3),
                     "end_seconds": round(max(0, c["end"] - start), 3),
                     "text": c["text"]}
                    for c in clip if c["end"] > start and c["start"] < end
                ],
                "_score": score,
                "_text": text,
                "_first": first,
                "_last": last,
            })

    candidates.sort(key=lambda x: (x["_score"], x["end_seconds"] - x["start_seconds"]), reverse=True)
    chosen = []
    for item in candidates:
        if any(item["start_seconds"] < old["end_seconds"] and item["end_seconds"] > old["start_seconds"] for old in chosen):
            continue
        chosen.append(item)
        if len(chosen) >= count:
            break

    # Near-duplicate transcript check, independent of temporal overlap.
    duplicate_indexes = set()
    for i, item in enumerate(chosen):
        for j in range(i + 1, len(chosen)):
            a, b = item["_text"], chosen[j]["_text"]
            from difflib import SequenceMatcher
            if len(_words(a)) >= 12 and len(_words(b)) >= 12 and SequenceMatcher(None, " ".join(_words(a)), " ".join(_words(b))).ratio() >= 0.84:
                duplicate_indexes.add(j)
    chosen = [item for i, item in enumerate(chosen) if i not in duplicate_indexes]

    shorts = []
    for item in chosen:
        shorts.append({k: item[k] for k in ("start_seconds", "end_seconds", "title", "description", "subtitles")})
    report = {
        "mode": "deterministic_fallback",
        "ai_used": False,
        "human_semantic_review_required": True,
        "warning": "No AI semantic review was available. Selection is based on SBV timing, punctuation and transparent text heuristics; verify the meaning and context before publishing.",
        "cue_count": len(cues),
        "candidate_count": len(candidates),
        "selected_count": len(shorts),
        "rejected_duplicate_count": len(duplicate_indexes),
        "selected": [{"start_seconds": x["start_seconds"], "end_seconds": x["end_seconds"],
                      "title": x["title"], "heuristic_score": x["_score"]} for x in chosen],
    }
    if not shorts:
        raise RuntimeError("Deterministic fallback found no safe 50-180 second sentence-complete candidates. No manifest was written.")
    return {"shorts": shorts}, report
