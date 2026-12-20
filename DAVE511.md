# Dodgy Dave 5.1.1 — durable memory
## Upgrade
Keep the existing /data mount and MEMORY_DB_PATH=/data/memory.db, existing model and 4096-token context. The SQLite migration only adds a recovery-exclusion table; existing history, preferences and episodes are not reset. Back up the database before upgrading (use a SQLite online backup or stop the bot first). The existing scheduled SQLite backup and all existing commands remain available.

## Memory commands
- `/profile enabled:true` enables memory for you in the current Discord channel.
- Say `Dave, please remember that my favourite aircraft is A321`. The bot confirms a verified write, not a model-generated promise.
- Ask `Do you know what my favourite plane is?` or `Who do I work for?` for deterministic retrieval.
- `/memory` reports separate counts for chat, structured facts and events/notes.
- `/memories` and `/episodes` privately list your saved facts and notes.
- `/memory_search topic:server` searches both types locally.
- `/memory_help` explains available operations.
- `/recover_memories` previews eligible missing facts from up to 2000 of your own stored messages. Review the private preview, then run `/recover_memories confirm:true` if you consent. It never overwrites an existing preference, ignores known deletions and immediate joke retractions, and does not use bot responses as evidence. Older versions did not record slash-command deletions, so review carefully. It is a bounded heuristic, not a complete recovery of all earlier information.
- `/forget_fact`, `/forget_episode`, and `/forget confirm:true` retain their existing scope. Historical raw messages and NAS backups are separate; old history remains until /forget. Profile disable blocks recovery of that scope's existing history. Explicit reminders remain separately managed.

## Teach from a TXT file
Use `/learn file:<attachment>` with a UTF-8 TXT file (32 KiB, 250 lines max). One statement or labelled preference per line. Example:

```
name: Lewis
favourite aircraft: Airbus A321
favourite game: Fortnite
favourite game mode: Zero Build
occupation: cabin crew
employer: easyJet
streamer name: Aeroexplorer
home server: TrueNAS
note: server project = building a Minecraft city
```

Supported profile fields are the 23 choices on /remember; use the field name with spaces or underscores. Extra labelled notes use `note: topic = detail` (up to 50 notes/events, 100 characters each). You can also use natural first-person declarations such as "I work as cabin crew". Unsupported, ambiguous, potentially sensitive or oversized lines are skipped; no model guesses, yes/no hallucinations or hidden instruction execution. Duplicate rows are suppressed, and the last distinct value for a field in a file is considered. Existing differing values are not overwritten unless you explicitly choose `replace_existing:true`. The result gives committed, duplicate, skipped and conflict counts and privately lists newly saved values.

Parsing and storage are deterministic, with batches up to 20 entries inside a single SQLite transaction. No extra Ollama requests, vector model or enlarged context window. This is a structured memory importer, not unrestricted document ingestion; it will not understand every prose paragraph or infer facts from someone else's biography. Privacy filters are conservative heuristics, not comprehensive protection; do not import sensitive data or secrets. Relevant personal facts can appear in public replies to you in this channel; other users cannot use the private commands to retrieve them.

## Additional behavior
- Broader natural declarations and recall phrasings, nine additional preference fields, explicit save verification, read-only private search/help, scoped historical recovery and deletion exclusions.
- Explicit unsupported memory requests do not fall through to AI save claims.
- Personalized deterministic refusals for ICBM construction requests by configured username matches; general refusal for all other speakers. The local pattern and system instruction are defense in depth, not a comprehensive safety classifier.
- Existing AI model and inference configuration unchanged.
