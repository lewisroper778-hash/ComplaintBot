# Dodgy Dave 5.2.1 — conversation refinement

No added slash commands. Keep the existing data volume and back it up first.

- **Reconsideration:** “try again”, “rethink your answer” or explicit negative
  feedback can revisit the most recent eligible, same-user factual, technical,
  reasoning or math question from the last 30 minutes. Mark the old exchange
  negative, rerun deterministic tools/research where applicable, bypass saved
  research receipts on retry, and request independent reconsideration from the
  model. If the exact target is unclear, private, expired or a reply to a
  specific older message, ask the speaker to paste the question. This is not
  independent factual verification.
- **Negative feedback:** do not reuse wrong answers as background examples
  for later questions; only the question and rating are carried in examples.
  Feedback is scoped, time-bounded and never applied to an arbitrary referenced
  reply. Explicit corrections and existing memory management remain.
- **Private memory review:** “show me my memories”, “what did we talk about
  yesterday?” or “what did I tell you about aviation?” send a bounded private
  review of that user's saved preferences, notes or own conversation excerpts.
  UK calendar boundaries are respected, including daylight saving changes.
  When DMs fail, never fall back to the public channel.
- **Style:** “keep your replies short”, “use plain English”, “be supportive”,
  “stop roasting me anymore”, “you can roast me again”, “use your normal
  personality” set permitted saved preferences; a banter opt-in never implies
  consent from other members. Repeated stock phrases are suppressed in casual
  replies after recent repetition, while explicit user phrase restrictions
  continue to apply.
- **Research:** “look up the Airbus A321” or “research [public topic]” invokes
  configured source providers even in manual mode. Personal, ambiguous and
  weapons-related requests are not sent as research queries. Providers must be
  enabled and have usable evidence; no claim of live web access otherwise.
- **Friendship:** “Leo is no longer my friend” removes the speaker's saved
  friendship note without inferring anything about Leo.
- **Context:** estimate remaining generation space, use a compact safety-first
  system prompt when needed, and ask the user to split a message if it still
  cannot fit. Estimates are conservative, not an exact tokenizer.

No changes to morning subscriptions, existing model, database schema or the
configured context limit. This is application-level adaptation, not training.
Actual model response quality and Discord delivery still need live testing.
