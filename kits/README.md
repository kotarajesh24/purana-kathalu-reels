# Production kits

One kit per episode: `kits/<post date>.md`. The model to copy is `kits/2026-12-09.md` (Mandavya Rishi).

Every kit has, in this order:
1. Story development: title, scripture source, hook, English summary, emotional arc, climax, clip plan.
2. Style, language and audio rules: fixed photorealistic style line, negative instructions,
   everyday spoken Telugu (vyavaharika, never grandhika), narrator rules, the Telugu audio instruction.
3. Character bible: CHAR_xx with fixed look, VOICE_xx profile, and a reference-image prompt.
4. Location bible: LOC_xx with fixed details and a reference-image prompt.
5. Clips: per CLIP_xx (8 s; the last may be 6 s) the characters, location, start image IMAGE_xx,
   end frame, speaker + voice + exact Telugu line + start/end seconds, a second-by-second schedule,
   the IMAGE prompt and one standalone FINAL FLOW PROMPT that repeats the audio rules.
6. Checks, fixes when Telugu speech fails, assembly, caption.

Rules: 9:16 vertical, photorealistic, all voices generated in Google Flow (characters speak where it
fits, an off-screen narrator fills the rest), no gore, no tables in kits, the exact Telugu line is
identical everywhere it appears. Also write `episodes/<post date>.json` with one segment per clip
(`say`, `speech_start`, `speech_end`, `image`) so captions line up with the Flow audio.
