# Dodgy Dave 5.3.0 — consolidated conversation and reliability update

This release proposal builds on the conversation-continuity repair. It does not
require a new Ollama model, larger context, new services, database migration, or
a reset of /data/memory.db. Keep the existing volume and environment settings.

## Changes

- Preserve recent complete user/assistant exchanges, prioritise the latest
  relevant question and answer, and recover authorised Discord reply targets.
- Honour explicit retries, corrections, revisions, and requests to continue
  an answer. Recover the original question from structured prompt metadata on
  automatic generation continuation instead of repeating the profile envelope.
- Estimate context cost including dense text and template overhead;
  preserve output space and excerpt oversized recent exchanges without
  changing stored SQLite content. Ollama performs exact model tokenization.
- Format mathematical output for Discord, without converting currency or
  code spans into equations.
- Use exact rational arithmetic for recognised passenger load, baggage and
  constant-rate fuel exercises and simple conversational inventory questions.
  Unknown clauses, ambiguity, impossible passenger loads, and unsupported
  arithmetic formats use the existing fallback rather than inventing inputs.
- Admit one queued conversation per active user/channel, and report excess
  requests rather than retaining an unlimited number of messages. Existing
  global Ollama concurrency limits remain in effect.
- Clear ephemeral reply/game/quiz/research context alongside explicit memory
  forget and opt-out operations. Exclude common raw secret shapes and IP
  addresses from automatic memory. Existing SQLite rows are not rewritten.
- Add /dave_help and improve /health and dashboard diagnostics with numeric
  counts, latest inference timings and token statistics. Metrics are per
  process, with latest completed generation metrics rather than lifetime totals.

## Verification

Run `python -m unittest discover -s tests -q`. Tests include the 220-seat
passenger exercise, inventory follow-ups and isolation, continuation with long
metadata, privacy patterns, queue admission and cancellation, plus existing
memory, research, entertainment and command regressions.

Before a separately approved production upgrade, back up the existing SQLite
database using the established backup procedure. Keep the same /data mount.
Smoke-test on Discord with two distinct users, a reply to a previous answer,
the passenger exercise, a correction, /health, and /dave_help. No live
Ollama/Discord benchmark was performed for this PR.
