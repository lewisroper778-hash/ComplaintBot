# Dave 5.5.0 — memory, language and mornings

Draft release for review. Based on 5.4.2 (9856371b4df95713db1c098c70658254d1c80580).
**Do not merge, publish a production image, or deploy until Lewis approves.**

## Changes

- Ordinary data stays in the existing SQLite database, scoped by Discord user and channel. No destructive schema migration or new service. The only new table is a channel/day greeting delivery ledger.
- Memory intent normalization recognises common typos and shorthand (e.g. "pls remeber my fav plane is A321", "wahts my fav plane"), plus natural recall and deletion. Values, names, code and aircraft designations are not spell-corrected.
- New structured favourite drink and sport fields; total slash-command choices remain within Discord's 25-choice limit.
- Explicit safe first-person facts outside the known fields can use bounded named notes (e.g. "remember my preferred seat is 12A", "remember I'm learning Python"). Recall and delete by exact topic. Unknown fields are not automatically inferred. Existing explicit note syntax, TXT /learn, consent, recovery and privacy limits remain.
- Multiple recognised preferences can be saved together with "and my"; failed compound parses do not partially save a malformed field. Explicit import continues to report skipped entries and conflicts.
- Read-after-write verification on notes, stricter sensitive/instruction-shaped input screening, atomic consent verification for history append, and bounded synonym matching for casual retrieval.
- More natural conversational shorthand routing ("what abt", "why tho", "wbu") without changing the actual model input. Technical / reasoning requests get a straight answer; mild banter stays gentle. Character canon answers more alternate identity/family questions without inference. Dave remains Dave, Harry remains his fictional husband and the children, Christmas story, photo and OCR functionality remain intact.
- Public channel greeting and optional personal DMs now begin at **09:00 Europe/London**, taking UK daylight saving into account. 12 openers × 32 wishes = 384 unique deterministic combinations in each rotation. Private greetings may use a screened name and trusted topic-specific phrases, never arbitrary note content. The public greeting uses no personal data, mass mentions or model calls.
- One configured public channel only. Persistent channel/day and user/day claims prevent duplicate deliveries after process restarts. The scan runs every minute, with catch-up until noon UK time if Dave starts late; a claimed but failed/ambiguous send is intentionally not retried.

## Settings (existing settings retain their meaning)

| Setting | Default | Meaning |
| --- | --- | --- |
| DAVE_MORNING_GREETINGS | true | Master switch for the daily morning loop |
| DAVE_CHANNEL_MORNING_GREETING | true | Send the public daily greeting to the configured channel |
| DAVE_MORNING_CHANNEL_ID | COMPLAINT_CHANNEL_ID | Optional single public channel override; must belong to GUILD_ID when configured |
| DAVE_AUTO_PROFILE | existing setting | Preserve current consent and enrolment behaviour |

Private DMs still require opt-in: "send me good morning messages every day". Stop via "stop morning greetings", including in a DM. Existing memory and morning subscriptions are not reset. No additional model, API plan, GPU or token-window change is required.

## Verification and limitations

Run `python -m unittest discover -s tests -v`. The repository's PR workflow also installs dependencies and validates the container. Live Discord, Ollama, and TrueNAS deployment are separate acceptance checks: use a staging bot, a protected copy of the existing database, and synthetic user identities. Never expose tokens in logs or commit them. Before production deployment, back up /data/memory.db using the existing database backup workflow and retain the data mount. If rollback is necessary, use the previous image with the same compatible database; retain the backup.

This is deterministic intent expansion and conservative persistent memory, not unlimited human-like cognition. Unsupported, ambiguous or sensitive claims may require explicit safe note syntax or clarification. Existing 50-note and 100-character value limits remain; privacy filters are heuristic, not a guarantee that arbitrary sensitive text is detectable. The local model's reasoning ability remains model-dependent. No production image has been published or deployed.
