# SBV Shorts: AI-first with deterministic fallback

The research workflow follows this order:

1. Parse and validate the SBV file. Invalid timestamps or unsafe source timing stop the run; the source is never silently repaired by guessing.
2. Ask OpenAI to identify complete, useful Shorts from the timestamped transcript.
3. Validate candidate JSON, exact SBV cue boundaries, 50-180 second duration, transcript completeness heuristics, overlap and duplicate rules.
4. Ask AI for a final review. If AI research or final review fails for any reason (missing key, rate limit/cooldown, API outage, malformed JSON, schema failure or rejected clips), switch to the deterministic fallback.
5. The fallback uses only SBV cue timing, punctuation-based sentence boundaries, transcript text heuristics and deterministic ranking. It never invents or paraphrases spoken captions.
6. The fallback produces fewer than the requested count if it cannot find enough safe candidates. If it cannot establish sentence boundaries or find any eligible clip, it fails closed and does not write a manifest.
7. sbv_review_report.json records the mode, AI failure reason, candidate count, selected count and review warning. GitHub Actions also displays the mode in the run summary.

## Important limitation

A deterministic program cannot reliably understand the spiritual meaning, context, factual correctness or teaching value of a Hindi discourse the way a capable language model or human reviewer can. Its score is a transparent heuristic, not a semantic truth score. Therefore every fallback result is explicitly marked as requiring human semantic review before publication. AI-produced results also remain subject to the existing human review/approval process.

## Safety rules

- Preserve original Hindi SBV caption text verbatim.
- Use only existing cue boundaries for clip starts and ends.
- Clip duration must be 50-180 seconds.
- Do not split a sentence or accept an obvious dangling connector.
- Reject overlapping and near-duplicate selections.
- Do not force 10 clips when fewer pass.
- Never publish a partial manifest after incomplete AI review.
- Keep the manifest's existing {shorts:[...]} structure unchanged.