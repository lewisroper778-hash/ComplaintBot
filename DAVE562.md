# Dave 5.6.2 — Exact byte decoding and clarification

Explicit binary and hexadecimal-to-text requests decode bytes directly as
strict UTF-8, rather than asking either language model. Supports spaced
bytes, continuous digits and natural binary questions such as "what is
01001000 01101001 in text", even after a correction addressed to Dave.
Invalid groups and non-UTF-8 input are reported instead of guessed.
The full message is parsed before chat truncation, with a 2000-character
payload limit and a single-message safe escaped output limit.

Decoded content is rendered as literal, unverified text in a code fence.
Backticks, backslashes and nonprintable characters are escaped. The conversion
turn is never sent to an LLM/cloud, interpreted as a Harry marker, decorated
for Adam, or saved in chat history/profile notes. Discord mentions remain
disabled; the bot's literal result is excluded from subsequent reply context.

Bare disagreement ("I don't think so Dave") asks which part needs checking,
rather than guessing an unrelated topic. The user can paste the original
question for exact re-evaluation. No database or Ollama changes are required.

## Local language translation

Use “Dave, translate hello into French”, “translate to English: bonjour”,
or “how do you say good morning in Spanish?”. Many named languages and
regional Portuguese/Chinese options are recognised. Each request is
limited to 600 characters; local Qwen (when configured as a resident
model) or the existing primary model translates without private history,
cloud requests, saved memories or personality suffixes. Small model
translations are approximate, not independently verified. No extra model,
package, or database migration is required.
