# SBV Shorts: OpenAI, local AI, then deterministic fallback

The research workflow follows this order:

1. Parse and validate the SBV file. Invalid timestamps or unsafe source timing stop the run; the source is never silently repaired by guessing.
2. Ask OpenAI to identify complete, useful Shorts from the timestamped transcript.
3. Validate candidate JSON, exact SBV cue boundaries, 50-180 second duration, transcript completeness heuristics, overlap and duplicate rules.
4. If OpenAI is unavailable, rate-limited, missing its key, or fails review, use a local Qwen 2.5 3B Instruct model through Ollama running on the GitHub Actions hosted runner. The model is downloaded and run on that runner; it is not dependent on the user's Windows PC.
5. Apply the same deterministic transcript checks and AI final review to local-model candidates. SBV remains the sole authority for spoken words and timestamps.
6. If both OpenAI and the local model fail, switch to the deterministic Python fallback.
7. The deterministic fallback uses only SBV cue timing, punctuation-based sentence boundaries, transcript text heuristics and deterministic ranking. It never invents or paraphrases spoken captions.
8. The fallback produces fewer than the requested count if it cannot find enough safe candidates. It explicitly marks human semantic review as mandatory.

## Important limitation

The local Qwen model is a fallback, not a guarantee of human-level understanding. It can make mistakes, especially with long Hindi religious context. Deterministic validation checks timing, sentence completeness, exact cue boundaries, overlap and duplicates, but cannot independently prove theological correctness. Human review remains required before publication.

## Safety rules

- Preserve original Hindi SBV caption text verbatim.
- Use only existing cue boundaries for clip starts and ends.
- Clip duration must be 50-180 seconds.
- Do not split a sentence or accept an obvious dangling connector.
- Reject overlapping and near-duplicate selections.
- Do not force 10 clips when fewer pass the quality checks.
- Never publish a partial manifest after incomplete AI review.
- Keep the manifest's existing {shorts:[...]} structure unchanged.
