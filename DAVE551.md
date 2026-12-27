# Dave 5.5.1 — visual follow-up correction

Live Discord testing revealed that local Qwen vision succeeded, but the next
Nemotron review had no original image-analysis context: media turns were
intentionally excluded from the persistent conversation history.

The fix retains a bounded, non-sensitive *text description* for up to five
minutes in process memory for the same channel and sender, only when their
memory profile is enabled. No image bytes, attachment URLs, private DM answers
or OCR fallbacks are retained by this feature. A new attachment, memory opt-out,
forget command, expiry, restart, or bounded-cache eviction clears the context.
It is not added to SQLite and is not sent to cloud inference.

An explicit image follow-up uses the saved description and question only,
routes to configured deep model (or primary for a single-model installation),
and explicitly acknowledges that the original image is not being viewed.
If no eligible context exists, ask the user to attach the image again.
Vision instructions discourage invented aircraft identifiers, locations, engine
types and other unsupported details; the token output cap is reduced to 192 to
help CPU latency. Accuracy and speed still need actual NAS/Discord testing.
No configuration change or database migration is required.

Acceptance test: upload a non-sensitive aircraft photo, ask for visible
observations, ask which model answered, then ask Dave to double-check the
aircraft identification. Expect the Qwen vision route followed by a Nemotron
visual follow-up, without unrelated old chat or unsupported verification
claims. Reattach the original image for fresh visual inspection.
