# Dave 5.6.5 — Natural translation requests

"Dave translate this [foreign text]", "translate: [text]", "can you translate
[text]" and "translate from Icelandic: [text]" now use the dedicated local
translator, with automatic language detection and English as the default
target. Existing explicitly specified targets still win. An empty request
asks for text instead of guessing; unsupported leading language directives
ask for clarification. The 5.6.4 glossary and second-model reviewer remain
active, subject to existing RAM and queue limits. No additional memory,
database migration or model installation.
