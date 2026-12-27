# Dave 5.6.0 — Collaborative Intelligence

This release incorporates the 5.5.1 visual continuity fix (PR #30). No database
migration, memory deletion, model download, cloud enablement or live deployment
is part of the change.

## Deployment configuration (after approval only)

Existing 5.5.0 exact pair (Qwen primary, Nemotron deep, Qwen vision) automatically
maps to Nemotron as text lead and Qwen as specialist. Other configurations retain
their existing routing. Alternatively explicitly configure:

- OLLAMA_MODEL=nemotron-3.5-bolt:e2b
- OLLAMA_DEEP_MODEL=qwen3.5:2b
- DAVE_VISION_MODEL=qwen3.5:2b
- OLLAMA_KEEP_ALIVE=-1, OLLAMA_PRELOAD=true
- OLLAMA_NUM_CTX=4096, OLLAMA_CONCURRENCY=1, OLLAMA_NUM_THREADS=4
- OLLAMA_QUEUE_SIZE=2, OLLAMA_QUEUE_TIMEOUT_SECONDS=180 (default changed from 20;
  explicit existing environment overrides remain respected).
- Ollama server: OLLAMA_MAX_LOADED_MODELS=2, OLLAMA_NUM_PARALLEL=1,
  OLLAMA_KEEP_ALIVE=-1; keep 8 GiB container limit as previously configured.

Deep text tasks go to Nemotron, not the Qwen partner. Residency is best-effort:
the prior guard refuses reload loops after eviction and defers cold weights on
low memory. Both models do not generate simultaneously with a single slot.

## Conversation and validation

Short clarifications stay local and use the latest scoped safe exchange rather
than launching research or including unrelated memory. Focused choices have a
small separate prompt. For two aircraft codes, validate the proposed response
against the supplied alternatives, retry once and fall back to an explicitly
subjective selection if both attempts fail. This is not a general aircraft
database or proof of factual correctness. Ordinary new chat no longer injects
unrelated recent history merely because it is conversational.

The bounded in-process cache (64 latest user/channel entries, five minutes)
stores only delivered text with a memory-enabled profile; attachments aren't
stored there. Same-user continuations remain scoped. Cross-member context
requires an explicit Discord reply to a tracked public Dave message owned by
that same cache entry, with exact text and a shareable flag: focused
nonpersonal choices or standalone factual responses generated without prior
private context. No other member's SQLite rows are read. Cross-member excerpts
are not inserted in persistent history. This is deliberately not blanket
channel-history ingestion. Opt-out/forget clears the user's cache.

## Visual collaboration

For specific identifications the resident Qwen first analyses the original
pixels; Nemotron receives the question and unverified observations only, and
can request a single reinspection by Qwen with the original pixels still in
the active media request. No image bytes or URLs are retained. The optional
review is limited to two additional calls and 120 seconds, only with at least
1024 MiB available and no queued inference. No cloud or additional model load.
If a check is skipped or incomplete, uncertainty remains; an image review
is not independent source verification. Simple images stay single-model.
Later follow-up uses PR #30's separate scoped visual-text cache; reattach for
new pixel analysis.

The /brain and /health commands report configured roles, last collaboration
status, queue limit, memory and residency; “which model answered that?” reports
the actual model chain for local media. Queue capacity remains bounded.

## Acceptance checks on the NAS

1. Ask “Dave are you more of an A318 or a A380?” and then “the what?”.
   Dave should select a supplied option, not invent Airbus 25A or mix in
   unrelated stories. Reply from another member to the first answer; check
   no private profile information appears.
2. Send a nonpersonal aircraft photo. Check visible observations vs uncertainty.
   Ask which model answered. Depending on available memory and queue state,
   expect Qwen alone or Qwen → Nemotron → optional Qwen. Ask to double-check
   the identification; text review must acknowledge it cannot see old pixels.
3. Ask two members to send questions close together. Verify queue waits rather
   than timing out after 20 seconds; it can still reject a full queue.
4. Run ollama ps and docker stats before/after actual image inference. Verify
   both models are still resident and memory is within the 8 GiB app limit.
   CPU response time and real visual accuracy require live testing.
