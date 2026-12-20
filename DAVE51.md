# Dodgy Dave 5.1 — Ultimate Companion candidate

Includes PR #15 and all 5.0 features. No destructive schema migration: the same /data/memory.db
mount is required. Version 5.1 is a release candidate until CI and the actual NAS checks pass.

## Intelligence and social behaviour

Intelligent mode is default. Deep Thinking automatically requests one extra model review for complex
technical/reasoning prompts or explicit requests to double-check, subject to current queue and available
memory. A completed review is not independent fact verification. Uses the same text model, one slot;
no separate Fast mode, but exact calculators, identity responses, local utilities and games are retained.
Review is bounded to 480 draft tokens, 280 review tokens and short output; longer answers may skip the
review to avoid truncating content. If resources are tight, returns ordinary Intelligent answer.
The previous research engine validates citations and combines evidence from configured Wikipedia/Brave
providers; revised prompt warns against silently resolving conflicting evidence. No guaranteed fact
checker or new Google integration. Group context includes only current speaker and names of explicitly
mentioned/replied-to members, never their private history. Existing fictional persona, tone and commands
remain intact. Sarcasm/intent/contradiction recognition is heuristic and model-dependent, not infallible.
Existing profile corrections overwrite preferences; does not train or fine-tune the model.

## Memory privacy

Default automatic enrollment is per channel and member, **only after notice is sent**. Existing explicit
profile opt-ins remain enabled. /profile enabled:false permanently disables new automatic storage and
retrieval for that scope; /forget removes old records and leaves a persistent opt-out. Explicit
/profile true re-enables. DAVE_AUTO_PROFILE=false requires explicit opt-in, while retaining protection.
Previously disabled profiles in old releases had no persisted opt-out marker: they receive the first-use
notice again. New automatic writes skip obvious sensitive/credential/URL/contact content, prompts
containing sensitive terms and long messages; this conservative regex filter is imperfect and cannot
guarantee detection of all sensitive information. Do not use the bot for confidential content. The owner
should publish a channel privacy notice before enabling automatic memory. No background scanning of
Discord; no cross-member disclosure. /memories, /memory, /episodes, /recall and /forget remain private.
Existing history stays on disk until explicitly erased; after opt-out it is not used. Adjacent identical
exchanges are deduplicated. Structured facts upsert by field. /recall searches literal older messages and
uses a CPU-only concept synonym similarity fallback; automatic retrieval uses a bounded 2,000-message
own-scope scan. This is lightweight lexical/concept retrieval, not a neural embedding model; arbitrary
paraphrases may be missed. User-provided memories are unverified, not evidence.

Daily consistent SQLite backups via SQLite backup API and quick_check, retain three files in
/data/backups, permissions 0600; disable with DAVE_BACKUPS=false. The profile deletion does not erase
previous backups; these expire through rotation. Protect backups/snapshots and do not restore them
casually (restoration can restore deleted records). Restricted to the owner. Backups capture whole DB and
may contain legacy private messages.

## Entertainment and integration

Existing quiz/party commands preserved. New cumulative quiz scores via /quiz_scores, points persisted by
channel/member; /forget or /profile false removes personal totals. Games include explicit Dave would you
rather, Dave gaming challenge, Dave start mystery, Dave mystery reveal and Dave conversation starter.
Mysteries and challenges are small authored pools, not full generated campaigns. Existing multiplayer
quiz remains, and a trophy appears at ten points. Existing spontaneous banter stays separate and opt-in,
persists across restart and is revoked by stop-banter, /profile false or /forget; no background unsolicited DM. Minecraft /minecraft reports only Java server
online/max player counts using read-only status handshake. Configure DAVE_MINECRAFT_HOST and
DAVE_MINECRAFT_PORT; no player identities, no chat bridge, no RCON or command execution.

## Local administration

DAVE_DASHBOARD_TOKEN: unset disables. Set a cryptographically random token of at least 32 characters.
Dashboard binds **127.0.0.1 inside the bot container**, port DAVE_DASHBOARD_PORT=8099, Basic Auth
username dave and token as password. GET / and /health report aggregate performance, memory headroom,
review/defer counters, host load, media busy flag, backup status and enabled-feature settings. No personal data,
tokens, raw logs or mutation endpoints; configuration still managed by TrueNAS app settings. Access
with a local authenticated tunnel or inspect locally inside the container, not public port forwarding.
The full interactive admin/settings panel, live logs, UI backup restore and version management are
not implemented; this is an authenticated read-only dashboard. HTTP Basic is not encryption; do not
expose publicly or bind to LAN. Use an authenticated TLS tunnel if adding browser access.

## Resources

i7-6700, 12 GB physical, Minecraft concurrently: retain OLLAMA_MODEL=nemotron-3.5-bolt:e2b,
OLLAMA_NUM_CTX=2048, OLLAMA_NUM_THREADS=4, OLLAMA_GPU_LAYERS=0, OLLAMA_CONCURRENCY=1,
OLLAMA_KEEP_ALIVE=-1, OLLAMA_PRELOAD=true. Server OLLAMA_NUM_PARALLEL=1 and MAX_LOADED_MODELS=1.
DAVE_DEEP_MIN_AVAILABLE_MIB=1536, DAVE_DEEP_MAX_LOAD=8 (one-minute load average), DAVE_MEDIA_MIN_AVAILABLE_MIB=2048. Headroom uses the smaller
of host MemAvailable and cgroup v2 available where measurable; it is a snapshot, not a reservation.
Heavy media pauses if below threshold. Keep voice, TTS and vision disabled until tested individually.
See DAVE5.md for speech/vision setup and limitations. No storage/swap/OS changes. The existing
voice-recv package is experimental and cannot be validated by mocked tests.

## Verification and deployment

CI workflow tests both Python source and the built container without publishing. No live Discord login,
real Ollama inference, actual Minecraft server, TrueNAS resources or real voice protocol tested by unit
tests. A CI build is necessary but not sufficient for live readiness. Do not deploy until the main
publish workflow succeeds and its exact immutable digest has been checked. Do not pull latest blindly.

On TrueNAS, after verified publication, replace VERIFIED_DIGEST below with the real sha256:... digest.
First back up the app config (contains tokens; do not share) and SQLite database consistently while app
stopped or with existing SQLite backup mechanism. Preserve the /data bind mount and old image.

```sh
davebackup=$(mktemp /tmp/dave-config.XXXXXX)
sudo midclt call app.config complaintbot > "$davebackup"
sudo docker pull ghcr.io/lewisroper778-hash/complaintbot@VERIFIED_DIGEST
sudo docker tag ghcr.io/lewisroper778-hash/complaintbot@VERIFIED_DIGEST ghcr.io/lewisroper778-hash/complaintbot:dave-v5.1.0
sudo midclt call -j app.update complaintbot "$(jq -c 'del(.ix_certificate_authorities,.ix_certificates,.ix_context,.ix_volumes,.release_name)|.image.tag="dave-v5.1.0"|.image.pull_policy="missing"|{values:.}' "$davebackup")"
sudo docker logs --tail 30 ix-complaintbot-complaintbot-1
sudo docker exec ix-ollama-ollama-1 ollama ps
free -h
sudo docker stats --no-stream
```
Rollback in the same shell (or set davebackup to saved path; never overwrite/delete DB):
```sh
sudo midclt call -j app.update complaintbot "$(jq -c 'del(.ix_certificate_authorities,.ix_certificates,.ix_context,.ix_volumes,.release_name)|{values:.}' "$davebackup")"
sudo docker logs --tail 30 ix-complaintbot-complaintbot-1
```
Check /botstatus, /health, existing memory, identity, separate speaker preferences, no unsolicited
mentions, calculator, research/source receipts, game scoring, opt-out across restart, backup files,
dashboard authentication, Minecraft status, then optional media. If rollback uses older versions,
automatic opt-out safeguards may not exist there; preserve the new database and the notice policy.
