# Dave 5.6.2 — Exact binary decoding

Explicit binary-to-text requests now decode bytes directly as strict UTF-8,
rather than asking either language model. Supports space/newline-separated
8-bit groups or a continuous bit string, including multibyte Unicode.
Invalid groups and non-UTF-8 input are reported rather than guessed.
The decoder uses the full original message, before the normal chat input
truncation, with a 2000-character binary input limit.

Decoded content is presented as literal, unverified text in a code fence,
with backticks and nonprintable characters escaped. It is never executed,
sent to an LLM/cloud, interpreted as a Harry marker, decorated for Adam, or
stored in chat history/profile notes. Discord mentions remain disabled.
No database or Ollama configuration changes are required.
