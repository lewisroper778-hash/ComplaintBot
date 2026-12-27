# Dave 5.6.1 — Harry phone takeover and tagged memories

Any case-insensitive “okay daddy” or “okay, daddy” in a message in Dave's configured
chat channel triggers a scripted, clearly fictional Harry phone takeover, even
without addressing Dave by name. No model or network call is needed. It respects
existing profanity/banter preferences and explicit privacy/stop controls.

A sentence ending with the marker is an explicit request to save its preceding
text as a private tagged note, under the current channel and sender only.
A mid-sentence marker triggers the cameo but does not mark that sentence for
storage. Multiple tagged sentences in one message are handled separately.
Existing privacy filters, enabled profile requirement, 100-character note limit,
50-note quota and deletion controls apply; rejected or excessive entries are not
silently truncated. Repeated notes are deduplicated. Recognised first-person
preferences also update the standard profile field for direct recall.
The scripted Harry answer and untagged conversation are not added to memory by
this feature; no changes to database schema or Ollama settings.

Use /episodes or /memory_search to inspect notes, /forget_episode to remove
individual notes, or the normal memory opt-out command. No cloud calls.
