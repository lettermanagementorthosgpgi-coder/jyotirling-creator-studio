# SBV Shorts: small-task local Ollama, OpenAI, then deterministic fallback

The research workflow follows this order:

1. Parse and validate the SBV file. Invalid timestamps or unsafe source timing stop the run; the source is never silently repaired by guessing.
2. Ask the local Qwen 2.5 3B Instruct model through Ollama first. It runs on the GitHub Actions hosted runner, not the user's Windows PC.
3. Give Ollama overlapping 5-minute transcript windows, advancing by 2.5 minutes. Ask it for at most two simple candidate records per window instead of a large score matrix.
4. Review each selected Short separately in a narrow final-review request. This avoids sending all ten Shorts and their transcript cues in one large prompt.
5. Validate exact SBV cue boundaries, 50-180 second duration, transcript completeness heuristics, overlap and duplicate rules. SBV remains the sole authority for spoken words and timestamps.
6. If local Ollama cannot complete the task, try OpenAI. If both AI providers fail, switch to the deterministic Python fallback.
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
