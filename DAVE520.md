# Dodgy Dave 5.2.0

No new slash commands. Existing commands, data and safety controls remain supported.
Keep the existing /data volume and model configuration. Back up before updating.

## Morning messages
Ask in Dave's configured channel: "Dave, send me a morning greeting every day".
Each consenting user receives a different private message between 08:00 and noon
Europe/London, including UK daylight-saving. Templates adapt to ordinary saved
interests and preferred name, use no extra Ollama requests and don't guess daily
plans. "Stop morning greetings" works in that channel or a direct message.
A persistent daily claim prevents duplicate delivery even on reboot. A failed DM
is not retried or posted in public; the next day is a new attempt. Users must
allow private messages and opt in, independently of memory enrollment.
DAVE_MORNING_GREETINGS=false disables the scheduler.

## Conversational learning
"That was correct" or "That was wrong" records explicit feedback on the latest
saved exchange, independently per channel/user. Related feedback is retrieved
as unverified examples, not factual evidence. Long safe answers are saved as
bounded excerpts rather than discarded. Existing automatic preference extraction,
correction, humour and context routing continue; common leading question typos
are recognised and explicit first-person friendship claims can become scoped
notes. No inference of other people's relationships. Existing automatic research
requires RESEARCH_MODE=auto and provider configuration. Recent sourced receipts
for suitable definition/explanation questions can be reused for one hour, scoped
to the same user/channel, with an explicit cached-answer label. No live data is
cached intentionally, and no permanent external facts are asserted.

Natural controls: "stop remembering me", "start remembering me", "forget that"
(latest retained exchange and matching preference), "forget note friend leo",
"forget everything about me" (gives explicit confirmation wording). Full deletion
does not erase existing backup files. Morning subscriptions and feedback are
removed on profile opt-out. Raw private data is not shared across users.

## Resource behaviour
Context compaction prioritises the immediate exchange, preserves the configured
window, and conservatively limits optional profile, recap, examples and history.
Automatic extra checks remain resource-gated. Transient Ollama connection failures
are retried once before a streamed preview; no duplicate visible response.
Existing backup job also runs SQLite PRAGMA optimize and logs available memory.
Keep existing Ollama keep_alive and preload settings. No background AI inference.
 
This is application-level learning, not model training. Sarcasm detection,
correction, research reliability and the model's reasoning remain imperfect;
the changes are scoped rules and prompt/context improvements. Simulated Discord
and SQLite tests do not establish actual production model quality.
