# Dodgy Dave 5.0 — Intelligence & Companion Update

Includes the full PR #15 4.4.1 baseline. No change to existing SQLite schema or mount;
keep `/mnt/Apps/dodgydave:/data` and `MEMORY_DB_PATH=/data/memory.db`.

## Features and usage
- Short fictional identity and distinct speaker/Dave/third-person preferences.
  "Who are you?" uses the authored personality reply; "your favourite plane"
  refers to Dave's A350, not the speaker's saved plane.
- Existing local calculator, conversions, aviation reasoning, conversation games,
  reminders and group quiz remain available. Start a group quiz with
  "Dave start group quiz"; players use "Dave quiz answer a/b/c" and
  "Dave quiz leaderboard". Host can stop the game.
- Research answers directly, with validated source receipts available via
  "Dave sources?" or /research sources:true. Research is not a live Google
  integration: Wikipedia and optionally Brave are the existing providers.
  RESEARCH_MODE=auto sends public questions to configured external providers;
  never sends profile or private recall data. Inform your Discord members.
- /profile true enables preferences and existing episodic memory. /recall topic
  searches up to 5,000 of your own saved turns, including older than the normal
  context window, and returns at most five private literal excerpts. Not semantic
  embeddings, not a factual record; current structured preferences supersede old
  statements. /profile false disables recall; /forget confirm:true also deletes
  existing chat history. Existing ordinary history is retained by default.
- "Dave, double-check your answer..." requests a bounded second model pass for
  AI-routed questions. DAVE_AUTO_CHECK=true additionally reviews longer reasoning
  questions. The review is the same model, not independent verification; local
  calculator and research validation still take precedence. Disabled automatic
  reviews by default to avoid doubling inference work.
- DAVE_ADDRESS_ONLY=true plus DAVE_SPONTANEOUS=true allows /spontaneous enabled:true
  for occasional local gaming jokes only about consenting speakers' messages.
  Opt-in is per channel/member, expires on restart, max one joke per channel
  per ten minutes, 25% chance for supported phrases. /spontaneous false, /forget,
  /profile false or a stop-banter request revoke it. No background AI generation.
- /health privately reports inference speed, requests, counters, review and media
  status, memory peak of bot process (not the separate Ollama service).

## Optional media (experimental)
All flags are off by default. One media operation at a time; no persistent media
files, no transcript/image added to memory, no external speech API. Discord itself
may retain messages/attachments according to its own policies.

| Setting | Usage |
|---|---|
| DAVE_TTS=true | /say text; local eSpeak NG British English (synthetic, not cloned). |
| DAVE_VOICE=true | /voice_listen consent:true [speak_reply:true]; explicitly starts an 8-second session; only invoking member's PCM retained. Reply is ephemeral unless speaking is explicitly selected. |
| DAVE_WHISPER_MODEL=/data/whisper-tiny.en | Pre-provision a local CTranslate2 faster-whisper tiny.en model directory, including model.bin, tokenizer.json, config.json. No auto-download; worker CPU int8, two threads, max 60s. |
| DAVE_VISION_MODEL= | Explicitly set a downloaded Ollama vision-capable model; /describe_image image question. At most 4 MiB/16 MP JPEG, PNG or WebP; resized to 768 px, metadata stripped. |

Voice requires Discord Connect/Speak permissions and a working voice connection.
The voice receiver is a pre-release dependency; Discord's evolving encrypted
voice protocol may make receive unavailable even if TTS works. Verify in a
private test voice channel before enabling for friends. Leave the channel during
capture to cancel. No hands-free listening or background microphone access.
The bot joins only on demand and disconnects in finally. Other users' packets
are discarded; voice replies are audible to other voice-channel members.
Only use media commands in the configured bot channel (or guild channels if unset).
Do not install an unverified model from an arbitrary source; obtain the intended
faster-whisper model from its official distributor and copy its local model files
into the existing mount, then enable voice.

## TrueNAS i7-6700, 12 GB with Minecraft
Use the current text model rather than a new larger model:
```
OLLAMA_MODEL=nemotron-3.5-bolt:e2b
OLLAMA_NUM_CTX=2048
OLLAMA_NUM_THREADS=4
OLLAMA_GPU_LAYERS=0
OLLAMA_CONCURRENCY=1
OLLAMA_KEEP_ALIVE=-1
OLLAMA_PRELOAD=true
DAVE_AUTO_CHECK=false
DAVE_VOICE=false
DAVE_TTS=false
DAVE_VISION_MODEL=
```
Ollama server: OLLAMA_MAX_LOADED_MODELS=1, OLLAMA_NUM_PARALLEL=1.
8.7 GB container limit is a ceiling, not reserved RAM; the text model previously
showed ~4.2 GB loaded. Minecraft can grow and compete for physical RAM. No swap
or storage modifications. Watch free -h, docker stats and ollama ps. Speech worker
adds short-lived RAM/CPU; voice decode is experimental. Turn off voice/vision if
Minecraft lags or host available memory becomes low. Vision may evict the
resident text model; vision unloads on completion, so the next normal text
question may cold-load (~105 seconds on this NAS previously). Do not assume a
chosen vision model fits; validate while Minecraft is idle before enabling.

## Release and deployment
Wait until the main build/push workflow succeeds and verify the published
immutable image digest and commit. The following commands are templates;
replace VERIFIED_DIGEST with the confirmed sha256 digest, not a guessed tag.
Keep the existing image and config backup for rollback. Run on TrueNAS:
```sh
sudo docker pull ghcr.io/lewisroper778-hash/complaintbot@VERIFIED_DIGEST
sudo docker tag ghcr.io/lewisroper778-hash/complaintbot@VERIFIED_DIGEST ghcr.io/lewisroper778-hash/complaintbot:dave-v5.0.0
davebackup=$(mktemp /tmp/dave-config.XXXXXX)
sudo midclt call app.config complaintbot > "$davebackup"
sudo midclt call -j app.update complaintbot "$(jq -c 'del(.ix_certificate_authorities,.ix_certificates,.ix_context,.ix_volumes,.release_name) | .image.tag="dave-v5.0.0" | .image.pull_policy="missing" | {values:.}' "$davebackup")"
sudo docker logs --tail 30 ix-complaintbot-complaintbot-1
sudo docker exec ix-ollama-ollama-1 ollama ps
free -h
```
Config backup contains secrets; keep owner-only, do not post it to chat. Back up
the SQLite database consistently with the app stopped before deployment. To roll
back, restore the old saved app configuration using the same jq deletion filter
and `{values:.}`, keeping the data mount exactly as before. Do not delete the DB.
Test /botstatus, /health, /memory, identity, independent preferences, calculation,
research sources and group quiz. Verify each optional media feature separately.
Unit tests use mocks/local data; neither actual Discord voice, actual speech model,
nor vision inference performance on your NAS was validated by those tests.
