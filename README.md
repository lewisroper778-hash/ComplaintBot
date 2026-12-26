## Dave 5.5.0 (draft)

[Memory, natural language, personality and daily 09:00 greetings — release notes](DAVE550.md). This version is for review before deployment.

## Free cloud specialist (OpenRouter)

Set `OPENROUTER_API_KEY` in the ComplaintBot app environment (never commit the key). With a key, eligible standalone complex questions automatically use the pinned `nvidia/nemotron-3.5-super-vl:free` model; ordinary chat, memory, replies and personal requests remain local. Server entry terms must disclose eligible external cloud use; Dave does not repeat a per-channel notice. He sends only a screened current question, never the local prompt, profile, name, or history. Screening is deliberately conservative and cannot detect all personal data: do not include it in questions. NVIDIA may collect inputs, so do not send personal or confidential information.

The API request explicitly caps prompt, completion, request and image pricing at zero, disables provider fallback, and uses no paid tools. Use a dedicated unfunded key/account (no paid credits or BYOK). The persistent `cloud_quota.db` beside the memory DB counts attempts in a rolling 24-hour window (default 50, lower with `DAVE_CLOUD_DAILY_LIMIT`); no prompts are stored. The cloud route allows up to 90 seconds and 2400 output tokens (including model reasoning), automatically falling back to local inference on errors, quota exhaustion, or denied eligibility. It requires reported zero cost and stops further cloud requests persistently if the charge cannot be verified (the safety lock is stored in cloud_quota.db; an administrator must investigate and explicitly clear only the safety_lock row, never delete the quota history). /health reports the last outcome, HTTP status, elapsed time and output-token count without logging prompts, response bodies or keys. Server managers can run /cloudtest for a fixed arithmetic request and remaining quota; the test counts toward the quota. `DAVE_CLOUD_ENABLED=false` disables it. Keep existing personal memory storage intact.

For `/describe_image`, the `nonpersonal` option confirms the attachment contains no faces, personal or confidential information. Only then is cloud vision attempted; private images stay local and the existing `DAVE_VISION_MODEL` is used when configured. Without a local vision model, Dave reads screenshot text locally via Tesseract OCR and his local chat model; OCR alone cannot describe objects or people in photos. Images are not automatically sent to cloud services. `/describe_video` accepts an uploaded MP4 under 8 MiB, up to 60 seconds and 1080p. It extracts up to three downscaled visual samples locally using FFmpeg (no audio, no full-video understanding). Nonpersonal frames can be analysed in one free cloud call; if that fails and a local vision model is configured, one midpoint frame is described locally. Files are temporary. Only share media you have permission to share. Social links from Instagram, TikTok and YouTube use a matching Discord preview when available, analysed locally; Dave does not download, watch or bypass restrictions on the linked video. When no preview exists, he requests a caption/transcript or authorised upload.

Deep educational questions are routed to the specialist before automatic research; explicit research requests, current facts and source requests retain evidence-based research routing. The cloud model reviews questions independently but does not verify against live sources. Local deterministic maths, memory, personal requests, replies and ordinary chat remain local.

**Secondary provider:** not enabled or called in this release. After OpenRouter is confirmed on the NAS, a secondary provider can be considered only with independently verified zero-cost routing, a separate persistent quota, privacy screening, and no paid model substitution. If no eligible free provider is available Dave stays local.

## Natural chat and Christmas greeting

The new public features work from ordinary chat in Dave's configured channel. For example:
- "Dave, what can you do?", "Dave, how are you running?", "Dave, which model answered that?"
- Send a JPEG/PNG/WebP (under 4 MiB, 16 MP) directly in Dave's channel, with or without a caption. No confirmation phrase is required for local analysis. Screenshots are read with local English OCR; a configured DAVE_VISION_MODEL gives full local photo understanding. Without a vision model, Dave cannot reliably describe non-text photos. You can optionally mark an eligible image nonpersonal in its original caption (only if it has no faces or personal/confidential details) to allow the existing free cloud route. No automatic forwarding, image memory storage or model downloads. Ask for a private reply when needed.
- Uploaded MP4 retains separate cloud eligibility confirmation if no local vision model is configured. The short-lived pending video is scoped to the same user/channel, never persisted or forwarded before confirmation.
- Attach a PDF, text or caption file and ask "Dave, read this" or ask to analyse it privately; "Dave, summarise this transcript: [paste text]" and "Dave, summarise this article [public HTTPS URL]" also work.
- Attach an authorised speech recording and confirm "Dave, this is authorised speech" only when sharing is permitted and there is no music. Local Whisper and RAM requirements still apply.
- "Dave, save project name: next step", "Dave, what were we working on?", "Dave, finish project name."
- Server managers can say "Dave, test the cloud connection" to run the fixed free diagnostic. Optional older slash aliases can be restored with DAVE_LEGACY_MEDIA_COMMANDS=true; existing administration and other legacy commands remain available.

The administrator confirms that the server entry terms already explain memory and external cloud treatment. Dave no longer repeats the automatic onboarding data-recording or cloud notice. New profiles still respect DAVE_AUTO_PROFILE and persistent opt-out. People can say "stop remembering me", "show me my memories", or "forget everything about me"; private media and confidential information must not be transmitted to cloud services. Do not use automatic enrolment unless entry terms cover ordinary memory and cloud use.

Annual greeting: on 25 December at 09:00 UK time (a check every 15 seconds, catch-up until 09:59 if Dave restarts), Dave sends one festive message signed by Dodgy Dave, Harry, Chardonnay, Kevin McNugget and Barry Biscuit, including a real @everyone ping only in that message. The configured DAVE_CHRISTMAS_CHANNEL_ID defaults to COMPLAINT_CHANNEL_ID; no channel means no send. Give Dave the Discord Mention Everyone permission for the ping to work. The persistent channel/date claim prevents duplicate mass pings across restarts; failed/ambiguous delivery is deliberately not retried. Set DAVE_CHRISTMAS_GREETING=false to disable. A pre-rendered local MP4 at DAVE_CHRISTMAS_VIDEO_PATH (default /app/ChristmasGreeting.mp4, under 8 MiB) is attached if present; no live generation is required. The text still sends if the video asset is missing.

## Dave 5.4.2 hotfix

- Fictional Christmas present canon: Dave asked Harry for an RTX gaming PC; Harry proudly gave Dave a bright pink alphabet toy laptop with a toy mouse. Dave can answer gift questions without relying on the text model.
- Natural selfie/appearance requests attach the administrator-supplied local image at DAVE_SELFIE_PATH (default /data/Dave_Selfie.png; PNG/JPEG/WebP, max 8 MiB). Asking to see Harry’s Christmas gift attaches the separate DAVE_PRESENT_PATH image (default /data/Dave_Christmas_Present.png, same limits). The profile picture is a separate administrator-uploaded Discord avatar. No user images are reused and no image is generated or forwarded at runtime.
- Approved Dave artwork recognition replies exactly `Iye mush, thats me` to known character images or screenshots containing a sufficiently large copy. Five supplied artwork fingerprints are bundled (no originals or face embeddings); matching is a local, bounded whole-image comparison and works without a vision model. Unknown identity questions receive a cautious response rather than a guess. Up to three attached images can be checked locally; explicit text-reading tasks retain the normal OCR route. Operator-approved additional references can be configured using DAVE_SELFIE_PATH, DAVE_PRESENT_PATH, DAVE_PROFILE_PATH (default /data/Dave_Profile.png) and DAVE_COVER_PATH (default /data/Dave_Cover.png). Chat uploads cannot edit the reference set. Highly cropped/tiny/altered images may not match; normal media size limits apply.
- More ordinary pronoun, attribute and recap follow-ups preserve the latest relevant same-user/channel exchanges. Casual chat can also include up to three recent safe pairs in its existing bounded context window, without relying exclusively on keyword matching. Explicit opt-outs, correction boundaries and user isolation remain intact. No database schema changes or context-window increase.

- OCR replies now answer clear questions in images directly, react to an addressed note in character, and preserve explicitly requested transcription or summarisation. A bounded retry handles simple question echoes. The fictional Christmas milk joke is recognised in a clearly addressed character letter. All extracted text stays local and is treated as untrusted content; no commands or external actions are executed from an image.
- Unified character canon: Harry is Dave's fictional husband (male, he/him/his), a human portrayal of Lewis's named ChatGPT persona: a friendly, witty, affectionate, technically capable British-style AI mate who enjoys playful banter, aviation and gaming conversations. Dave's family and Harry's identity are bundled with the software, not learned from users. The existing Christmas video (hand-heart during “Love you all” and final music lift) is unchanged.
- Also fixes natural “remember this – my favourite colour is blue” requests, including varied dash/colon punctuation, without bypassing profile permissions or privacy checks.
- No Christmas greeting/schedule, asset, SQLite schema, storage, consent, or Docker dependency changes. Existing files remain on the NAS; the Discord avatar is still an administrator-uploaded image.

## Dave 5.4.1 hotfix

- Family banter recognises Harry as Dave's fictional husband, the three children, status questions and the Christmas divorce/milk joke. It does not assign real relationships to members or force jokes in serious chat.
- Screenshots and photos respond immediately in ordinary chat, without a confirmation phrase; offline OCR requires no extra LLM (DAVE_IMAGE_OCR=false disables OCR). Local vision remains optional for non-text photos. Existing SQLite memory, Christmas eligibility/scheduling, video path, and cloud consent constraints are unchanged.

## Dave 5.4.0 readiness and advanced tools

- Complex public educational requests are automatically preferred for free cloud inference. Polite phrasing and technical terms are recognised without stripping arbitrary private details. A 10-minute, 32-entry RAM-only answer cache is restricted to the same profile-enabled channel/user and is cleared on opt-out/forget. Rechecks bypass caching; provider errors trigger a cooldown and shorter retry budget. No secondary provider is activated.
- `/lastanswer` or "Dave, which model answered that?" shows your own previous route, model/tool and latency. `/health` and the authenticated loopback dashboard show route, response, quota, model residency, headroom and backup counters without exposing prompts, credentials or another member's data.
- The monitor samples headroom every 20 seconds. Background cold reloads require at least ~5.5 GiB host headroom for Q8 (2 GiB for the other configured default); already-loaded runners are not evicted. Background backups defer while chat/inference/media is busy. Requests lasting more than 25 seconds get a temporary progress reply. No extra local model is loaded automatically.
- Exact supported maths uses the existing deterministic calculator. Standalone numerical equations in model replies are independently checked, and Python fenced blocks are syntax-checked without execution. Dave is instructed to distinguish assumptions, opinions and facts, and to ask clarifying questions. Neither syntax checking nor an LLM self-review guarantees factual or programme correctness.
- `/project save` (or "Dave, save project NAME: NEXT STEP"), `/project list` and `/project finish` store explicitly stated ongoing projects in existing per-user SQLite episode records; a clear “let’s come back to this later” saves the preceding safe same-user question as a paused topic, respecting profile opt-out/deletion. Title up to 55 chars; next step up to 100 chars. Explicit withdrawal of a matching saved preference removes that outdated fact. Older historical statements remain unverified, not authoritative.
- `/read_document`: PDF (first ten pages, text extraction using a resource-limited Poppler subprocess), TXT, MD, CSV, SRT or VTT under 4 MiB. `/analyse_transcript` accepts supplied captions/transcripts. These are processed **locally**, with a bounded excerpt and no automatic memory storage or cloud transmission. Scanned PDFs requiring OCR and full long-document analysis are not supported.
- `/summarise_page`: directly accessible public HTTPS HTML/plain text, no query tokens/credentials, private address ranges, redirects, login bypass, scripts or external embedded content. DNS addresses are pinned after validation; cookies, proxies and compressed responses are disabled. Only bounded visible text is read, then summarised locally. Research must be enabled. This does not obtain protected social video transcripts; supply captions/transcript via text or attachment.
- `/transcribe_audio`: authorised uploaded speech under 8 MiB, first 30 seconds, no music, processed locally using an administrator-provisioned Whisper model at `DAVE_WHISPER_MODEL`. It requires 2 GiB headroom by default, runs one speech worker and does not save the transcript. No model is downloaded automatically. The live NAS needs that optional model installed before transcription can work.
- Video analysis samples five bounded candidate frames, picks three for cloud visual analysis, and does not listen to audio or claim a full-video review. Media prompts treat images/text as untrusted; misleading claims can be flagged but require independent source research to verify. Cloud privacy restrictions remain unchanged.
- Release verification: run `python -m unittest discover -s tests -v` and Docker container regression tests. On the NAS, keep the existing /data mount, use a staging bot/token if testing before cutover, run /cloudtest with synthetic data, test public images and uploaded clips with authorised contents, and check memory headroom/ollama ps before enabling optional speech/local vision.

## Current Nemotron Q8 configuration

The current default for Dave is `nemotron-3.5-bolt:e2b-q8_0` (5.0 GB model file). It is a higher-precision E2B build, not a guaranteed intelligence or performance improvement. Runtime RAM may exceed the 6 GiB Ollama container budget; test under load before deployment.

On TrueNAS, pull the model in the Ollama container first and set these environment variables in the **ComplaintBot** app:

```dotenv
OLLAMA_MODEL=nemotron-3.5-bolt:e2b-q8_0
OLLAMA_NUM_CTX=4096
OLLAMA_KEEP_ALIVE=-1
OLLAMA_PRELOAD=true
OLLAMA_CONCURRENCY=1
OLLAMA_GPU_LAYERS=0
OLLAMA_NUM_THREADS=6
```

Explicit old environment variables still override the code defaults. On the **Ollama** app set `OLLAMA_NUM_PARALLEL=1` and `OLLAMA_MAX_LOADED_MODELS=1`; set its memory limit to 6 GiB only if the host has sufficient headroom. With indefinite keep-alive and preload enabled, Dave checks Ollama every two minutes and reloads the model if no runner is loaded. It avoids evicting other models during those checks and never downloads models automatically.

Keep the existing `/data` mount and SQLite database unchanged. Check `ollama ps`, `docker stats` and response time after switching. If the new model is too slow or exceeds the RAM allowance, set `OLLAMA_MODEL=nemotron-3.5-bolt:e2b` and optionally reduce `OLLAMA_NUM_CTX=2048` and `OLLAMA_NUM_THREADS=4`. Older release notes below describe historical defaults.

# ComplaintBot

A Discord conversational and complaint-roasting bot that uses your existing Ollama server.

**Previous upgrade: [Dodgy Dave 5.2.1 — conversational refinement](DAVE521.md).** Previous: [5.2.0 natural learning and mornings](DAVE520.md), [5.1.2 conversation repair](DAVE512.md), [5.1.1 durable memory](DAVE511.md).

## Important: this package does not install Ollama

It connects to the Ollama service already running on your network:
- URL: `http://YOUR_OLLAMA_HOST:YOUR_OLLAMA_PORT`
- Model: `llama3.2:3b` (explicit Qwen model overrides remain supported)

Change `OLLAMA_URL` if your NAS address or published Ollama port changes. Keep Ollama on your trusted LAN; do not expose its API directly to the public internet.

## 1. Create the Discord bot

1. Open the Discord Developer Portal: https://discord.com/developers/applications
2. Create an application named `ComplaintBot`.
3. Open **Bot** and create/reset its bot token. Copy it privately.
4. Under **OAuth2 → URL Generator**, select `bot` and `applications.commands`.
5. Give it the `Send Messages` permission, then use the generated URL to invite it to your server.
6. Do not share the bot token or commit it to Git.

## 2. Configure

Copy `.env.example` to `.env` and add your Discord bot token.

Set:
- `OLLAMA_URL=http://YOUR_OLLAMA_HOST:YOUR_OLLAMA_PORT`
- `OLLAMA_MODEL=llama3.2:3b`

Optional: set `GUILD_ID` to your Discord server ID while testing. Set `COMPLAINT_CHANNEL_ID` to enable conversational chat in that channel and restrict /complaint to it. With `0`, conversational chat is disabled and /complaint is unrestricted.

## 3. Persistent conversation memory

On TrueNAS, mount your dedicated dataset (for example `/mnt/<pool>/dodgydave`) as a writable Host Path at `/data` **in the ComplaintBot container**, not Ollama. The bot creates `/data/memory.db` automatically on startup. Ensure the bot process can write to the directory. Startup fails if the database cannot be initialized.

For Compose, the default bind mount is `./data:/data`; set `MEMORY_HOST_PATH` in your local .env to the dataset's absolute host path instead. `MEMORY_DB_PATH` defaults to `/data/memory.db` and can be overridden for local development. Keep the same mount across rebuilds and updates.

Successful conversational exchanges are retained on disk, segregated by Discord channel ID and user ID. Dave 2.3 ranks up to the 200 most recent complete exchanges in the same scope by keyword overlap with the **user** side of each exchange. Recent exchanges break ties, and explicit follow-ups also include the last exchange. Unmatched standalone messages do not get unrelated history. Standalone numeric maths requests skip history altogether to avoid replaying a previous wrong answer. `HISTORY_MESSAGES` defaults to 8 (including the latest user message); the inference client may further drop complete exchanges to fit the context. All older exchanges remain on disk, but this bounded keyword retrieval is not a full semantic search. /complaint remains standalone and does not save its text into chat history. Pre-upgrade in-RAM history cannot be migrated after a restart.

**Privacy:** Tell members of the configured chat channel that their AI conversations are saved on your NAS until deleted. Replies are visible in Discord; do not share secrets. Restrict filesystem access to trusted administrators, and never commit the database or its backups to Git. /memory and /forget are private interaction replies and apply only to the invoking user's history in the current channel. They do not delete Discord messages or copies in snapshots/backups. SQLite secure_delete is enabled for logical deletion; this does not guarantee removal from storage snapshots or physical media.

For backups, use a TrueNAS dataset snapshot or SQLite's backup API; do not copy a live database file alone while writes are in progress. Configure backup retention separately in TrueNAS. No automatic backup schedule is installed by the bot.

## 4. Run with Docker Compose

On a Linux machine or supported TrueNAS app environment with Docker Compose available, put the project files in one folder and run:

```sh
docker compose up -d --build
docker compose logs -f complaintbot
```

This compose file deliberately contains only ComplaintBot. It reuses your existing Ollama service and does not create a second Ollama container.

## 5. Discord commands

- `/complaint text:<your complaint>` — generate a roast.
- `/botstatus` — show Dave version, model, AI endpoint, inference and research settings.
- `/research question:Why do aeroplanes fly?` — explicitly search enabled external providers for a public question (when enabled).
- `/calculate expression:(180-45+27)/2+19` — exact arithmetic (returns 100 without Ollama).
- `/memory` — privately show how many conversation exchanges you have saved in this channel.
- `/forget confirm:true` — delete your own saved exchanges and structured profile in this channel (requires confirmation).
- `/profile enabled:true` — opt in to structured personal memory in this channel; false deletes the structured profile and disables automatic preference learning.
- `/remember field:favourite_aircraft value:Airbus A321` — add or correct your own preference.
- `/memories` — inspect your personal profile privately.
- `/forget_fact field:favourite_aircraft` — delete that structured preference (old chat history is unchanged).

Global slash-command registration can take a little while. Setting `GUILD_ID` makes testing commands appear faster in that server.

## 6. Tests

Run `python -m unittest discover -s tests -v` from the project directory. Tests cover consent-based profiles, scoped memory isolation, retrieval and deletion, tone and reply context, streaming/continuation and message splitting, arithmetic safety and regression cases, request routing, mocked research providers and grounded-answer fallback, response limits, and mocked Ollama responses (including timings and resource limits). They use temporary databases and do not require a Discord token or a live Ollama instance.

## Dodgy Dave 4.3.2 — Party games

- In normal Discord chat, say `Hey Dave, Kiss, Marry, Kill with Boris Johnson, Danny DeVito and David Cameron`, or `KMK: José, 李小龍, O’Connor`. No celebrity list, lookup or model is needed: any three distinct user-supplied names are shuffled into one role each, with **Eliminate (game only)** instead of a literal threat. This is a hypothetical party game, not a statement about actual people or consent.
- Full names, fictional characters, nicknames and Unicode scripts are supported. Separate three names with commas, newlines, semicolons, pipes or “and”; use double quotes around names containing these separators. Discord mention tokens and URLs are not accepted; enter the display name as text. Names are limited to 120 characters each. Ambiguous, missing or duplicate names prompt for clarification.
- Ask `kiss marry kill` to start without names, then supply them on the next turn. An explicit follow-up such as `who would you kiss who would you marry and who would you kill?` repeats the last completed round's picks in the same configured channel, even for a different member. This shared state contains only the explicitly posted public names and picks, is bounded, expires after 15 minutes, is not persisted separately and is lost on restart. Existing private profile and conversation-history isolation is unchanged; clearing the initiating user's game/memory also clears their shared round.
- Also try `truth or dare`, `two truths and a lie`, `never have I ever`, `this or that` or `would you rather fly or drive?`. These use local, bounded prompts or playful choices; no new slash commands. Existing quiz, riddle and number games remain available. Serious-context and clean-tone overrides still apply. Genuine threats are not party-game requests.
- No inference, research or new database migration is required for the supported local game turns; existing chat-memory settings remain in effect. Llama 3.2 3B and Qwen configuration remain unchanged.

- The owner-authored “top or bottom?” house joke replies instantly with “yaas queen, bottom all the way go big or go home” for direct conversational variants, not unrelated technical questions. This is persona banter, not a real sexual identity or experience; serious-context and banter opt-outs receive a neutral AI acknowledgement instead.

### 4.3.2 — Context and realistic conversation upgrade

- Explicit hypothetical, fictional and joking language is recognised locally. Dave is instructed to answer hypothetical scenarios using realistic assumptions, distinguish fiction from fact, and avoid saving jokes as preferences. A joke marker such as “just kidding”, “only joking”, or a trailing “lol” stops automatic preference learning; a direct “I was only joking” retracts the preceding matching saved preference if present. Raw messages remain in existing history until /forget. He cannot reliably detect every sarcastic claim or independently verify what people say.
- Opt-in personal preferences now include favourite airline, food, music, game mode and current project, in addition to the existing fields. Say “My favourite airline is easyJet”, “What's my favourite airline?”, “No, I meant Jet2” (immediately after setting a preference), or “Forget my favourite airline”. Explicit saved preferences and corrections are acknowledged locally without a model call; recall uses the current user's stored value, not a generated guess. Unknown values are acknowledged as unsaved. The existing /profile, /memories, /remember and /forget_fact controls continue to work; natural deletion does not delete raw exchanges.
- Short follow-ups such as “make it shorter”, “what does that mean?” and “I meant…” prioritise the immediate same-user exchange; explicit permitted replies override unrelated history. Missing or inaccessible references get a focused clarification instead of guessing. Old model replies remain unverified and are not used as factual evidence. Explicit hypothetical and fictional queries don't go to auto research.
- Memory retrieval normalises common plurals, discards directly retracted turns from retrieval, omits unrelated personal preferences and uses query-relevant recap rather than dumping random old topics. No other user's private profile, chat history, or reminders are supplied. The configured channel and individual consent rules remain unchanged.
- No database migration, model change, dependency change or additional inference pass. All new fields use the existing SQLite preference table; conversation history stays intact. This is lightweight, rule-based context handling for small local models, not a guarantee that every possible request will be correctly understood.

## Dodgy Dave 4.3.1 — Intelligence and Research Fix

- Stable, narrowly matched educational questions (e.g. why aeroplanes fly, how wings generate lift, what photosynthesis is, why the sky is blue) use the local factual model rather than automatically contacting research providers. The default short-answer budget is capped at 180 tokens; detailed requests retain the existing larger budget. Current facts, ambiguous or more specific questions, explicit source requests, and manual /research retain the research path. This is a conservative pattern-based router, not a general knowledge classifier. The local model can still make mistakes.
- Explicit research into why aeroplanes fly rewrites the query toward aerodynamics, wing lift, airflow and pressure. It requires explanatory physics passages, not airway routes or mere keyword matches; answer validation and fallback use the same relevance gate. Other causal questions require explanatory evidence and longer queries require more keyword coverage. This is still heuristic, not semantic fact-checking.
- Search retries only if the first lookup returns candidates but no usable evidence. A single useful result does not trigger another request just to find a second source. Existing privacy, provider limits, caching, citation checks, deterministic research temperature and one-inference budget are unchanged.
- Standalone requests such as "Dave, stop swearing", "please keep it clean" and "no more swearing" receive an immediate clean acknowledgement without contacting Ollama, even during the ordinary chat cooldown. They remain serialized with any in-progress reply for that member. The same-user recent-turn suppression applies to the next two saved exchanges, not other members. Use the existing opt-in profile setting for a lasting banter opt-out.
- More varied consent-aware roast/comeback lines, plus recent joke motif avoidance (not just exact repetition). Serious contexts, individual opt-outs and configured personality levels still take precedence.
- Natural preference questions like "Airbus or Boeing?", "Boeing vs Airbus", or "Which is better, Airbus or Boeing?" get Dave's authored Airbus preference and the owner's casket punchline, explicitly described as banter rather than a safety assessment. Serious/clean contexts receive a non-morbid preference. Actual safety, accident statistics, engineering or performance questions do not match this joke route. No separate slash command, external call or inference for the preference.
- Llama 3.2 3B remains the default; Qwen models and existing CPU, storage, memory, reminders, research, streaming and commands are retained. No migrations, new dependencies or environment changes required.

Regression tests use mocked provider results (including a deliberately irrelevant airway article) and mocked Discord/Ollama interactions. Live response quality and time on the NAS still require confirmation.

## Dodgy Dave 4.3 — Llama Edition (historical)

Default model: `llama3.2:3b` (text only). Existing explicit `OLLAMA_MODEL` settings override this; no automatic fallback loads a second model. Qwen2.5 3B and 1.5B remain selectable. The current CPU defaults are four threads, 4096 context tokens, zero GPU layers, one inference slot, 300 seconds total generation timeout, and 30-minute keep-alive. Existing environment overrides are respected.

On the TrueNAS host shell (adjust the container name if different):

```sh
sudo docker exec -it ix-ollama-ollama-1 ollama pull llama3.2:3b
sudo docker exec ix-ollama-ollama-1 ollama list
```

Before switching the bot, optionally benchmark on the same host. Avoid overlapping benchmark requests with Discord traffic; unload other loaded models if RAM is tight.

```sh
sudo docker exec -it ix-ollama-ollama-1 ollama run llama3.2:3b --verbose "Explain why aeroplanes fly in three short sentences."
```

After release approval, edit ComplaintBot in the TrueNAS Apps WebUI to use the approved image and set `OLLAMA_MODEL=llama3.2:3b`. Leave the existing `/data` mount, database, tokens and research settings unchanged. Ollama's model store must be persistent too: use a separate dataset from ComplaintBot's private database. Do not remove or move the existing database during this upgrade. Confirm the model, **Dodgy Dave 4.3** and **Streaming: True** in `/botstatus`. To return to Qwen, select a downloaded model such as `qwen2.5:3b` in that same environment setting.

- The Llama text family uses an abbreviated system prompt, compact nonempty context, top-p 0.9, top-k 40 and repeat penalty 1.1 for both buffered and live generation. Casual conversation, creative requests and complaints use temperature 0.85; serious, clean and technical turns stay at most 0.3, factual chat 0.1, structured research and maths 0.0. Qwen keeps its existing sampling and prompt. No changes to research validation, calculator, memory schema or commands.
- Llama 3.2 and Qwen2.5 text models support throttled sentence-level streaming with one bounded continuation, repetition detection, reasoning-tag filtering and Discord splitting; unknown/thinking models remain preview-disabled. Streaming diagnostics include model, temperature, prompt/output tokens and generation speed.
- Local banter recognises narrowly matched colloquial misspellings, e.g. "dave, your a muppet", "how r u mate?", "wot you doing", and "alrite Dave". Mixed or substantive messages still go through normal routing. Stronger varied British replies and consented comebacks avoid repeating recent lines; without consent, insults directed at Dave get situational or self-deprecating responses. Your existing individual opt-out, serious-context checks and profanity levels take precedence.
- Try a greeting, a typo-heavy comeback, a consensual roast, an opt-out, a serious message, an arithmetic question, a factual question with sources, and a longer response. Confirm memory survives a restart and stays isolated. No new dependencies or commands, no database migration, no voice or images.

Model sampling and prompt changes are tuning choices, not guarantees of faster generation or better factual accuracy. The regression tests use mocked Ollama responses and Discord interactions; benchmark real response quality, RAM and token rates on the NAS before deciding to keep Llama. For instant banter, replies do not require either model.

## Dodgy Dave 4.2 — Hybrid Personality Engine (historical)

Ordinary Discord chat now has a narrow, authored fast path for greetings (including "Alright Dave, you dodgy bastard!"), check-ins, banter aimed at Dave, explicit self-roast requests, gaming wins/losses, thanks, goodnights and a few playful AI questions. It uses short, independently written British replies in clean, moderate and strong profanity tiers. It does **not** send those requests to Ollama or web search. Real questions, longer mixed requests, stories and unrecognised chat keep the existing AI pipeline.

- The instant route runs only in casual mode with sarcasm >=75, British humour >=50 and friendliness >=50. Swearing <50 uses clean lines, 50–79 moderate language, >=80 stronger profanity. Existing default levels remain 100/100/100/85; explicit values take precedence. `DAVE_INSTANT_BANTER=false` disables the authored route entirely; normal AI chat retains its personality prompt.
- It never interpolates names or arbitrary user text, never roasts third parties, and a direct insult toward Dave gets a self-deprecating comeback, not a personal insult back. The personal roast intent requires an explicit self-roast request and the existing consent policy. Existing clean/supportive/technical modes, opt-outs and serious-context checks override the route; a direct stop request suppresses banter now and for the next two same-user turns. Use the saved `banter:no` preference for lasting opt-out. Reply references to other or unknown users bypass the fast path.
- Recent same-channel/same-user history (up to 10 assistant replies) prevents immediate reuse of an authored line. If a tier's finite bank is exhausted, normal AI handles the turn rather than recycling recent lines. No new storage or new data retention. Games, explicit profile actions, reminders and deterministic tools take priority. Existing streaming works normally on generated answers; instant lines are delivered as one ordinary reply.
- Normal AI casual prompts also favour one or two punchy sentences when appropriate, no repeated names or assistant filler; detailed and factual answers keep their existing token budgets and research logic.

Deployment: preserve your existing model, context, timeout, thread and GPU settings, data mount, Discord credentials and all research configuration. In `/botstatus`, check **Dodgy Dave 4.2** and **Instant banter: True**. Try repeated greetings, "You're about as useful as a chocolate teapot", "I've lost ten games of Fortnite in a row", "Roast me, don't hold back", a quiz, then a factual question. Test with a second member whose profile has banter disabled. The fast path is deliberately limited, finite and heuristically routed; generated humour and serious-context detection are not guaranteed perfect. No extra model or dependencies, no new slash commands, no database migration.

## Dodgy Dave 4.1 — Absolute Menace Edition

This is a personality/routing update, not a new model. Preserve the existing Qwen2.5 3B CPU settings, Discord credentials, `/data` mount, database and research/reminder configuration. No migration, extra model calls or runtime dependencies.

- Ordinary conversation now actively invites dry British humour and occasional natural profanity even without a banter keyword. Short greetings, explicit self-roast requests and insults aimed at Dave stay local; actual factual questions still use the existing research routing.
- Dave can make self-deprecating comebacks, joke about gaming mishaps and joke with the group about shared situations. He does not have permission to roast other people. Individual roasting requires that speaker's explicit request or an opted-in profile preference. Inside jokes use only relevant, opted-in memories scoped to the speaker and channel.
- Serious/distress context (including recent same-user turns), supportive mode, opt-out and direct requests to stop banter override the playful tone. Technical/factual/math responses prioritise accuracy. The `/complaint` command also respects these overrides.
- Default levels are 100 sarcasm, 100 British humour, 100 swearing and 85 friendliness; explicit existing environment values still take precedence. Lower swearing to 0 for clean language. The old 65 setting now permits occasional natural swearing in casual chats.
- Use `/profile enabled:true` then `/remember field:banter value:yes` to welcome playful personal roasting, or `value:no` to opt out. `value:mild` allows situational jokes but no automatic personal roasting. In 4.1 a direct stop request applied to the current reply; 4.2 extends this to the next two same-user turns. Use the saved setting for a persistent opt-out. `/mode style:supportive` or `technical` is also available. A one-off "roast me" does not save consent.
- Try "How are you?", "You've played like a toaster" (or "You're a toaster"), "I've lost ten games in a row", "Roast me", "Stop swearing", and a serious question. Compare from two accounts in the same channel, including one with banter disabled. Check `/botstatus` for 4.1.

### Entertainment through ordinary chat (no new commands)

- "I'm bored" or "entertain us" can start a playful would-you-rather in casual mode. "Quiz me", "give us a quiz", "tell me a riddle", "let's play would you rather", "let's play a game" start local games. "Stop game" ends one.
- Quizzes have three questions and a score; answer A/B/C or the exact answer. For riddles, reply with the answer or prefix a guess with "my guess is"; "I give up" reveals the answer. Guess-the-number uses 1–20 and five guesses. Would-you-rather accepts A/B. Unrelated messages continue through normal routing.
- Games are private in **state scope**, not message visibility: only the initiating user's answers in that channel control the game. Replies are public as usual. State is ephemeral (15 minutes of inactivity, at most 128 active games, oldest evicted, not persisted across restart; cleared on /forget, profile disable or detected serious context). Game exchanges still use existing chat history. The question banks are finite; recent prompts are avoided when possible. No extra inference or network required.
- "Call me Captain Bollocks", "my nickname is ..." and similar explicit first-person declarations use the existing preferred-name field when the profile is enabled. Without profile consent no structured nickname is stored. Standard conversation history still applies. Only the speaker's own context can inform callbacks. Deleting the name removes the structured preference; name declarations are excluded from retrieved prompt history, but raw chat remains until /forget.
- For stories, jokes, comebacks, harmless debates, playful rivalry and gaming/aviation banter, Dave varies between deadpan, absurdity, observational comedy, mock outrage, self-deprecation and dramatic reactions, using one normal model request. He may offer a counterpoint instead of blindly agreeing. Facts, safety, consent and serious contexts override entertainment. No unprompted messages or unsolicited background processing.

These are deterministic game/routing and prompt changes, not a guarantee of humour quality, perfect distress detection, or perfect output compliance from a 3B model. Streaming is unchanged; generated replies are not independently moderated or semantically verified. No shared cross-user profiles or persistent group dossiers are created.

## Dodgy Dave 4.0 — AI Companion Edition

**Upgrade in place:** preserve the existing `/data` dataset mount, `MEMORY_DB_PATH`, Discord credentials, research key, channel ID, Ollama address and CPU settings. Keep Qwen2.5 3B, 4096 context, four CPU threads, one inference slot, zero GPU layers, 30-minute keep-alive and existing timeout if configured. 4.0 adds SQLite tables without rewriting or deleting existing conversation turns/profile facts. The existing model default is unchanged; no model download. Back up the database/dataset before an upgrade as usual. The only added runtime package is `tzdata` for daylight-saving-aware zones.

### Research and intelligence
- Ollama buffered research uses the [structured output API](https://docs.ollama.com/capabilities/structured-outputs) with a small JSON schema, 1–3 independently supported claims and numeric source IDs. Python validates the shape and citations and renders source markers and URLs. No raw JSON should be displayed. Unsupported numbers, URLs, wrong IDs and obvious contradictions still fail validation. Invalid or unavailable structured generation falls back to relevant quoted passages; older plain output still passes the strict existing validator. One research inference call (220 token budget including JSON syntax), no second model/embedding. Grounding is heuristic, not semantic verification, and can reject valid claims or accept incorrect ones.
- Research prioritises complementary sources; an alternate-query retry was available when fewer than two sources were useful (4.3.1 restricts this to no usable sources), only within the prior rate and retry limits. A bounded in-process LRU caches **public non-current** query evidence for five minutes (64 entries, hashed exact query keys, no conversations/profile data, no disk persistence); current and first-person questions skip cache. Manual research still has the existing privacy warning. Search and model responses are not guaranteed.
- Conversational greetings are routed locally; factual/math follow-ups avoid trusting earlier assistant answers. Correction messages encourage reconsideration rather than repeating old claims. Local utilities/calculator do not send external requests.
- Natural British personality, optional preferred name, running joke, conversation modes (auto, technical, supportive, banter, concise), tone adjustments for celebration/frustration and existing serious-context override. Dave remains an AI, not a human, and must not claim personal emotions or experiences. Real friendships are not simulated as obligations. Private histories remain isolated by channel and user even in a multi-member channel. No voice/images.
- UK time and a coarse elapsed conversation-gap cue use local clock and timezone data. No additional model call for companion context; existing streaming, continuation, repetition handling and bounded contexts remain.

### New commands and explicit local actions

| Command | Purpose |
| --- | --- |
| `/episode topic:flight sim detail:Passed my A321 landing practice` | Opt-in non-sensitive personal event; same topic replaces its previous value |
| `/episodes` | Private list of your saved events in this channel |
| `/forget_episode topic:flight sim` | Delete one event |
| `/mode style:technical` | Save an opt-in conversation style; serious context always overrides banter |
| `/remind minutes:10 text:Check the server` | Explicit one-off private Discord DM reminder, 1 minute to 30 days |
| `/reminders` | Private list including failed deliveries |
| `/cancel_reminder reminder_id:1` | Cancel one of your own pending or failed reminders |
| `/utility question:convert 100 km to miles` | Deterministic conversions, date maths, UK/local timezone clock |
| `/health` | Private uptime, bot peak resident RAM (not Ollama), reply/error counters, active inference, last token rate, research cache and reminder worker status |

Existing commands remain. Profile opt-in is required for episodes and style. Dave uses at most three topic-matched events, stored in a separate table with a 50-event per-scope limit. Events are explicitly declared, not inferred from private conversations. `remember event: flight sim = passed my A321 landing` and `remind me in 10 minutes to check the server` are complete, strict ordinary-chat alternatives. Personal data may appear in relevant public replies after opt-in; use private slash commands for sensitive interactions, and never store confidential information. Event deletion removes structured data and prevents replay of explicit natural event declarations; old messages still exist until `/forget` and Discord/NAS copies are separate. `/profile false` removes profile/preferences/events but not independently opted-in reminders or old history. `/forget confirm:true` removes all scoped chat/profile/event/reminder data. Existing SQLite permissions remain.

Reminders persist across restarts and are checked every 30 seconds in batches of at most ten. Maximum 20 per user/channel. They send to the requesting user's DM only, with mentions disabled; never post publicly if DMs are blocked. Failed or interrupted delivery is marked failed (no blind re-send), then can be cancelled and recreated. They are one-off, best-effort reminders, not a guaranteed exact-time service; outages defer delivery. No AI inference is involved.

Utilities support km/m/miles/nautical miles (`nm`)/ft, kg/lb/g, knots/km/h/mph/m/s, C/F, named timezones or IANA zones, dates in YYYY-MM-DD, days between/until and adding days. Examples: `time in New York`, `what time is it in the UK?`, `convert 100 knots to km/h`, `days between 2026-12-18 and 2026-12-25`. Unsupported requests fall through to ordinary chat or receive usage guidance from /utility.

### Verify after update
Run `/botstatus` (4.0), `/health`, ask the flight-duration question, then try calculator, time conversion and chat. Enable your profile, save and update an event, inspect and delete it, and test a 1-minute reminder with DMs enabled. Use another account/channel to verify scope. Automated tests use mocked providers/model/Discord DM delivery and temporary SQLite files; real TrueNAS inference, Discord gateway and search provider behaviour must be verified on your installation. New companion behaviour remains heuristic and depends on the small local model.

## Dodgy Dave 3.1.1: more natural grounded research

A research-only patch for the 3.1 flight-duration regression. Dave can combine cited evidence from multiple sources, prefer complementary passages and paraphrase common equivalent terms (for example, “speed over the ground” and “ground speed”). Grouped citations and citations at the end of a short paragraph are supported, but each sentence must pass the grounding checks. If the model omits citations entirely, Dave may attach them only when a complete sentence has a near-verbatim, concept-matched supporting passage and passes the usual checks; wrong or invented citations are not repaired.

If synthesis fails, up to two distinct complete, relevant excerpts are quoted with their source IDs instead of declaring that nothing could be verified. Insufficient relevant evidence still produces an explicit uncertainty response. This is heuristic grounding, not semantic verification: the model may still misunderstand evidence, and the validator may reject good paraphrases or admit incorrect claims. The patch retains the numerical, contradiction, URL and citation safeguards. It adds no model calls, dependencies, provider requests, database migrations, or configuration changes. The default user-agent and /botstatus version advance to 3.1.1; existing environment overrides remain valid.

Regression tests use the supplied flight-duration excerpt plus synthetic complementary sources and mocked Ollama replies. Test “Why do flight times differ depending on the direction of travel?” in Discord after deployment; a direct cited explanation is preferred, an attributed evidence fallback is still possible. Check logs for validation reasons, recovered citations and fallback decisions. Live search results and local inference can vary.

## Dodgy Dave 3.1: research and memory accuracy

3.1 is an in-place application upgrade, not a new model or database. Keep the existing TrueNAS host path mounted at `/data`, the `MEMORY_DB_PATH=/data/memory.db` setting, Discord credentials, channel configuration and research credentials. No SQLite migration, model download, or Ollama restart is required for this code change. The existing default model remains Qwen2.5 1.5B; on the i7-6700 with 12 GB RAM, the CPU-only `qwen2.5:3b` model is also supported. Retain the tested server settings (`OLLAMA_MODEL=qwen2.5:3b`, 4096 context, four CPU threads, one inference slot, 30-minute keep-alive and your existing 300-second timeout if configured). See the environment table for exact setting names.

- **Research:** public questions are rewritten into compact keywords; a directional flight-duration question prioritises the underlying physical mechanisms rather than matching destination names. A single alternate-query retry is allowed only when results were returned but none were relevant, within the existing provider-call rate limit. The original question remains the question given to Ollama. Ranking uses relevant answer-bearing sentences, a modest preference for government/academic domains, and a penalty for forum/Q&A pages. Question-only or off-topic passages are rejected. It uses at most one model call; no embeddings, second model, arbitrary URL fetching or extra package required.
- **Grounding:** only selected complete passages go into the answer prompt. Dave should answer naturally without forced greetings or banter. Citation indices, numerical tokens, topical overlap, sentence boundaries, negation and some explicit directional contradictions are checked. If rejected, a complete relevant source sentence is presented as a labelled excerpt, or Dave says he cannot verify the answer. These are heuristic safeguards, not semantic fact-checking; source snippets may be misleading or incomplete, and valid paraphrases can be rejected. Current answers still require web search and may be stale.
- **Routing:** recognised calculations run locally before external search; private/personal questions, creative writing, corrections, follow-ups and serious conversations stay local. General factual count questions can use research. Automatic routing is heuristic; use `/research` to explicitly research a public question. Only the current public question or its rewrite is sent to configured providers; no profile, history or reply text is attached.
- **Calculator:** `17.5% of 2400` → 420; `30 is what percentage of 200?` → 15%; `increase 100 by 15%` → 115. Supported standalone forms work in both chat and `/calculate`. Numeric binary `%` still means remainder. Exact rational arithmetic, syntax/size limits, safe parsing and zero-division checks remain. Unsupported multi-part requests are not partially solved.
- **Memory:** standalone factual questions avoid old conversation pairs and recaps. Factual follow-ups can use relevant prior user messages, but prior assistant responses are not included as evidence; explicit reply context is labelled unverified. Structured profile values take precedence over older declarations; straightforward corrections such as "Actually, my favourite aircraft is the A350" update opt-in profiles. Raw history stays until explicitly deleted with `/forget`. Ordinary non-factual chat retains scoped conversation history.
- **Diagnostics:** at INFO level, research logs provider/candidate/selected counts, query rewriting and retry flags, validation reason codes and fallback decisions, without logging query text, source URLs, profile contents or provider keys. Existing inference timing and Discord output controls remain.

### Review and test 3.1

Run `python -m unittest discover -s tests -v`. Regression tests use mocked web providers and inference, plus temporary SQLite databases. After explicitly approving deployment, use the existing TrueNAS application image update workflow; do not change the dataset mount. Check `/botstatus` for 3.1, then try these Discord messages:

1. "What's 17.5% of 2400?" — 420, no external lookup or inference.
2. "Why might a flight from London to Iceland take longer than the return flight?" — relevant cited explanation or explicit uncertainty, not a volcanic-eruption excerpt or unsupported distance.
3. "How many moons does Mars have?" — factual search in auto mode, not calculator routing.
4. Opt into a profile, state a favourite aircraft, correct it, and inspect `/memories`; verify another user/channel cannot see those facts.
5. Ask for a detailed reply and confirm existing streaming, continuation and Discord splitting remain available.

## Dave 3.0: accuracy and CPU-friendly Qwen2.5 1.5B

Dave 3.0 originally defaulted to `qwen2.5:1.5b`; Dave 4.3 defaults to Llama 3.2 3B. An explicit `OLLAMA_MODEL` still overrides it. Download the desired model in Ollama before switching. Current defaults for the i7-6700 / 12 GB RAM / GT 710:

| ComplaintBot variable | Default | Purpose |
| --- | --- | --- |
| OLLAMA_TIMEOUT_SECONDS | 300 | Maximum HTTP inference duration |
| OLLAMA_NUM_CTX | 4096 | Context size in tokens |
| OLLAMA_KEEP_ALIVE | 30m | Model stays loaded after a request |
| OLLAMA_CONCURRENCY | 1 | Simultaneous requests from this bot |
| OLLAMA_QUEUE_SIZE | 2 | Additional queued requests |
| OLLAMA_QUEUE_TIMEOUT_SECONDS | 20 | Maximum wait for an inference slot |
| OLLAMA_GPU_LAYERS | 0 | Request CPU-only inference (no GPU layers) |
| OLLAMA_NUM_THREADS | 4 | CPU inference threads |

### Accuracy and response speed

Normal chat uses a shorter personality prompt and request-specific temperature/output limits: mathematical questions 0.0/240 tokens, factual questions 0.1/400, detailed questions up to 800, creative writing up to 1200 and casual chat 0.55/150–300. The complaint roast retains its own style/settings. Classification is heuristic, not a guarantee of accuracy. Without enabled research, Dave still uses only a local small model and cannot independently verify factual claims.

The built-in arithmetic calculator supports decimal numbers, parentheses, unary signs, addition, subtraction, multiplication, division and remainder (%). It uses exact rational arithmetic and a restricted syntax tree; there is no arbitrary code execution. Expressions are bounded in length, complexity and numeric magnitude. Powers, floor division, functions and code are rejected. Non-integer results are returned as an exact fraction and, where useful, a decimal approximation.

Simple arithmetic requests in ordinary chat, plus strictly recognised passenger-count problems (up to four stops, with integer or half-passenger departures and integer arrivals), are solved directly without loading or consulting the model. For example, 180 passengers minus 45 plus 27, then half remain plus 19, produces **100**. Other word problems fall back to the model; for a guaranteed calculation, provide the explicit arithmetic expression with /calculate. Standalone /calculate does not add to conversation memory; successful ordinary chat calculations are saved like other chat replies.

### Dave 3.0 personality and personal memories

Normal replies are designed to be concise and natural, with less name repetition, less unnecessary agreement and fewer forced jokes. Serious or distress-related wording in the current or last two user turns overrides sarcasm and profanity. A member can opt in and set `banter` to `yes`, `mild`, or `no`. Tone detection is a heuristic, not a guarantee that the small language model will understand every situation.

| Environment variable | Default |
| --- | --- |
| DAVE_SARCASM | 100 |
| DAVE_BRITISH_HUMOUR | 100 |
| DAVE_SWEARING | 100 |
| DAVE_FRIENDLINESS | 85 |

Values are 0–100 and select coarse prompt behaviours (not literal probabilities). The serious-context override always takes priority.

**Consent and scope:** Profiles are off until each member uses /profile enabled:true. They are keyed by Discord channel and user IDs (not changing display names), so a member must separately opt in in another channel. New SQLite tables are created in the existing /data/memory.db; no migration deletes existing history. Supported fields are name, favourite_aircraft, favourite_game, hobby, interests, banter, running_joke and communication_style. Each holds one short non-sensitive value. Explicit /remember writes replace older values; simple first-person declarations such as "My favourite aircraft is the Airbus A321" can also update a field after opt-in. No model-inferred or third-party preferences are saved automatically. Sensitive-data checks are heuristic; do not save secrets. /memories, /remember, /profile and /forget_fact use ephemeral interaction responses.

A bounded extractive recap of the most recent four same-user messages (up to 120 characters each) is computed from the existing SQLite history for opted-in local conversations, avoiding additional summarisation inference. It is not an independent verified record. Profile facts and recap are only provided to the local model, never to search providers. Reply awareness admits a resolved reference only if it is the member's own message or a bot reply tracked to that same member/channel in a bounded in-memory map. Other members' responses, DMs, and unknown/restarted bot reply mappings are not used. Profiles may inform public replies in that channel; do not store confidential details. /forget_fact and /profile false remove structured entries, but earlier chat entries may still mention the same information; /forget confirm:true removes both saved chat and profile, and disables consent. Discord messages and storage backups are unaffected.

### Long answers and streaming

Normal chat now uses Ollama NDJSON streaming. For Qwen2.5, the bot may publish a completed-sentence preview and edit it at most once every 2.5 seconds, with mentions disabled. Other model families are buffered; potential reasoning tags disable previews and the final answer is filtered. Separate thinking fields never enter output. The model may still emit unmarked reasoning, so disable previews if you observe unwanted text. Research and complaint responses remain buffered (research must validate evidence before display).

If Ollama reports a token limit, Dave attempts at most one continuation (up to 240 tokens) using a bounded original request plus answer tail, sharing the same inference slot and 300-second default total generation deadline (4.3). Repeated-tail detection and overlap removal are heuristic. If the model is interrupted, loops or exhausts both budgets, an explicit notice is shown; no indefinite retries. Longer messages split into multiple Discord messages, preferring paragraph/sentence/word boundaries and respecting UTF-16 length. No ordinary-chat slicing at the old MAX_OUTPUT_CHARS limit. Research and complaint still use that setting and their existing bounded output path.

| Environment variable | Default | Purpose |
| --- | --- | --- |
| DAVE_MESSAGE_CHARS | 1900 | Maximum characters per ordinary Discord message (120–1900) |
| DAVE_MAX_REPLY_CHARS | 6000 | Normal generation character bound (500–10000) |
| DAVE_MAX_GENERATION_TOKENS | 1200 | Maximum initial response budget (150–1200) |
| DAVE_CONTINUATION_TOKENS | 240 | Additional budget, 0 disables continuation |
| DAVE_STREAM_REPLIES | true | Show throttled partial previews for Qwen2.5 |

The 4096 context default is subject to available NAS RAM, and existing explicit OLLAMA_NUM_CTX settings override it; change the TrueNAS app environment to 4096 if it was previously set to 2048. Four CPU threads, one inference slot, GPU layers=0 and 30-minute keep-alive remain. Longer generations take longer on CPU; reduce context or output budget if needed. No voice or image processing has been added.

### Optional external research (Dave 2.4)

Research is **off by default**. To enable it, edit the **ComplaintBot** app environment on TrueNAS (not Ollama), retain the existing storage mapping, then redeploy that app. No additional model or separate service is required.

| Variable | Default | Purpose |
| --- | --- | --- |
| RESEARCH_MODE | off | off = local only; manual = /research only; auto = eligible factual chat plus /research (stable educational questions stay local in 4.3.1) |
| RESEARCH_WIKIPEDIA | true | Enable English Wikipedia retrieval (no key) |
| BRAVE_SEARCH_API_KEY | empty | Optional Brave Search API key; enables general web snippets |
| RESEARCH_TIMEOUT_SECONDS | 8 | Per-provider request deadline |
| RESEARCH_REQUESTS_PER_MINUTE | 12 | Global per-bot limit on outgoing provider requests (both providers count separately) |
| RESEARCH_USER_AGENT | ComplaintBot/4.0 (Discord research assistant) | Descriptive Wikimedia user-agent; add your public contact URL/email as appropriate |

For automatic research set `RESEARCH_MODE=auto`. For privacy-conscious manual use set `RESEARCH_MODE=manual`. Wikipedia needs no API key. For broader web coverage, create a [Brave Search API key](https://api-dashboard.search.brave.com/) and set it in the TrueNAS app environment only. Check the provider's pricing and account limits; never expose or commit the key. See the [Brave web search API](https://api-dashboard.search.brave.com/api-reference/web/search/get) and [MediaWiki TextExtracts API](https://www.mediawiki.org/wiki/Extension:TextExtracts).

**Privacy:** Before enabling research, notify Discord members that eligible public questions are transmitted to the configured external providers and may be retained under those providers' terms. The bot sends only the current question; it does not automatically attach saved SQLite history, display names, Discord IDs or tokens. It blocks some obvious credentials, contacts and URLs, but this heuristic cannot detect all personal information. Do not send private or confidential content in a research-enabled channel. Manual /research is not saved to SQLite; automatic research answers in ordinary chat retain the existing per-user/channel memory behavior. Set mode back to off to disable all external queries.

Research performs one initial lookup per enabled provider, with at most one additional lookup using an alternate query when fewer than two usable sources are returned and the rate budget permits. There is a global single active lookup, bounded response sizes, no redirects, and no fetching arbitrary result URLs. The top two relevant excerpts are supplied as untrusted data to Ollama in a short separate prompt, with no prior chat. The model is asked to cite each claim and use only those excerpts. Source indices, lexical overlap and numbers are checked, and links are appended by the bot from the actual retrieved URLs. If the model makes unsupported numeric claims, fabricates citations, or fails to produce an acceptable answer, the bot returns up to two clearly attributed relevant source excerpts or states that it cannot verify the answer. If providers time out, are rate limited or return nothing relevant, there is no speculative AI fallback. Current/live questions require web search rather than Wikipedia alone; web snippets themselves may still be stale.

This is **not** full semantic fact-checking or full-page browsing. Search ranking, source reliability, passage relevance and model interpretation can still be wrong. Wikipedia is a general reference; Brave returns snippets, not a guarantee of authoritative sources. Inspect the linked sources before relying on important answers. Research may add up to twice the configured lookup deadline (only one retry) plus normal model generation. For best performance use short questions, and keep the existing four threads, one inference slot and 4096 token context. The calculator remains entirely local and skips research.

Responses now prefer complete sentence/word boundaries and preserve an explicit length notice or source links within the configured Discord message budget instead of abruptly slicing the text.

### Diagnostics

At INFO log level, inference records route, queue wait, elapsed time, model load time, prompt/output token counts, generation tokens per second, history pair count, temperature and completion reason. Unknown or malformed numeric counters are logged as zero. No prompts, replies, display names or raw Ollama errors are logged by the inference diagnostics. The bot indicates when the output token limit is reached. Keep-alive defaults to 30 minutes to reduce model reloads; this retains model RAM during idle time and can be overridden.

Both chat and /complaint share the same inference limit. The bot sends `think: false` to /api/chat, ignores the separate thinking field, and strips marked thinking traces (including closing-only tags); unmarked reasoning text cannot reliably be detected. It estimates a prompt budget and discards older complete turns first; token estimates are approximate and Ollama enforces the actual context. The complete history is still on disk. Errors produce short diagnostic-friendly Discord replies, without raw API bodies, and are not saved as successful conversation turns. No automatic retries are attempted.

If the model is killed again, inspect Ollama logs and container RAM limits; reducing context and concurrency cannot guarantee avoiding an operating-system kill. If necessary temporarily set `OLLAMA_KEEP_ALIVE=0` to free model RAM after each answer, or fall back to the installed smaller model. A separate server-side `OLLAMA_NUM_PARALLEL=1` on the **Ollama app** is recommended if other clients use the same server. Test with `ollama ps` during inference and confirm CPU processing; this bot cannot guarantee other clients respect its limits.

See [Ollama chat API](https://docs.ollama.com/api/chat), [thinking controls](https://docs.ollama.com/capabilities/thinking), and [Ollama FAQ](https://docs.ollama.com/faq).

## Troubleshooting

- If the bot cannot reach Ollama, test `http://YOUR_OLLAMA_HOST:YOUR_OLLAMA_PORT/api/tags` from the machine/container network where ComplaintBot runs.
- If that address works on your PC but not inside the bot container, check TrueNAS app networking and firewall rules. Do not make Ollama publicly accessible to fix this.
- If Discord commands do not appear, confirm the bot was invited with the `applications.commands` scope and check the container logs.

