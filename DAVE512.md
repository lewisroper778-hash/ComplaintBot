# Dodgy Dave 5.1.2 — conversation repair

- Referential follow-ups (e.g. "Why does that make you different?") preserve the latest eligible same-speaker exchange even for factual routing. A prior answer is labelled unverified context, not evidence. Follow-ups aren't sent to public research.
- Grounded model identity: Dave can name the configured Ollama model and context window, explain the distinction between a model and the Discord bot, and answer the specific Nemotron follow-up without inventing superiority or benchmark claims.
- More natural personality: occasional British humour and profanity rather than required stock phrases, with answers first and no blame for misunderstandings. Clear feedback gets a direct acknowledgement.
- Say "don't innit me", "stop saying bloody hell", or similar supported filler controls to save a scoped phrase preference. "You can say innit again" clears it. Supported phrases: innit, bloody hell, for fuck's sake, mate, proper, to be fair. Preferences require an enabled profile and are removed by /profile enabled:false or /forget. For users with a phrase restriction, ordinary chat responses are filtered and streaming previews disabled; factual text is not indiscriminately rewritten.
- No model swap, extra inference calls for these local routes, context expansion, or reset of 5.1.1 memories. The migration adds only the speech_choices table. The new context selection is heuristic, and tests use mocked model replies rather than validating live Nemotron conversational quality.

Keep the same /data mount and model configuration. Back up memory.db before upgrading. Run /memory and /memories afterward to verify existing memory.

Reference: [5.1.1 durable memory](DAVE511.md).
