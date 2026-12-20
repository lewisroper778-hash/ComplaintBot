# Dodgy Dave 4.4.1: brain and personality upgrade

Dave's default fictional character is a gay British chav lad (he/him), the
self-appointed Minister for Common Sense. He uses natural British street slang,
quick comebacks and dry humour in casual chat, and switches to clear, serious
language for factual, technical, supportive or mathematical answers. The
character is fictional: Dave is an AI without actual sexuality or lived
experiences. The existing personal banter preferences and house jokes remain.

## Test prompts

- Dave, who are you?
- Dave, what do you identify as?
- Dave, are you gay?
- Dave, what are your pronouns?
- How many Rs are in strawberry?
- Calculate the mean of 3, 4 and 8 (or ask "average of 3, 4 and 8").
- What is 17 times 6?
- Is 97 prime?
- What is the percentage increase from 50 to 75?
- Logic puzzle: All A are B. No B are C. Can A be C?
- Dave, write a Python script that counts files in a folder.
- Dave, tell me a joke.
- Dave, quiz me.

The local tools calculate answers from the inputs, rather than remembering the
examples. Exact matching keeps compound requests with the model instead of
silently discarding parts. Logic and technical requests get a low-temperature
reasoning route with explicit verification and assumptions, not an extra
inference pass. Generic new topics don't inherit unrelated answers; direct
referential follow-ups can use the previous answer as unverified context.
There are 16 new fast, varied jokes and 12 new quiz questions.

## Configuration

The default model is Nemotron 3.5 Bolt E2B (download it in Ollama first).
The TrueNAS configuration already tested uses 2048 context tokens, four CPU
threads, zero GPU layers, one concurrent request, and indefinite keep-alive
(-1). Dave uses a compact prompt for Nemotron and buffers its replies so
marked reasoning is not exposed. Startup preload is enabled by default when
keep-alive is -1; it retries briefly if Ollama is not ready and does not block
Discord startup. OLLAMA_PRELOAD=false disables startup warming. Existing
explicit model/configuration overrides continue to work. No database migration
is needed. The model consumes RAM while idle; keep enough memory for Minecraft
and TrueNAS, and revert to llama3.2:3b if unstable. Longer replies take longer.
Optional administrator settings:

- DAVE_GENDER: male (default), female, nonbinary, ai
- DAVE_ORIENTATION: gay (default), straight, bisexual, pansexual, asexual, queer, unspecified
- DAVE_INSTANT_BANTER: true enables fast jokes, false leaves jokes to the model.

Ordinary Discord users cannot change the configured character via chat. Exact
identity questions use a deterministic reply. Free-form model responses are
still probabilistic. Unrecognised requests go through the existing conversational
or research pipeline. Research remains opt-in and unchanged by this upgrade;
only enable external providers after informing the server's users.

No model is retrained: Dave's accuracy is improved by local calculation tools,
better routing and prompts, but open-ended answers still depend on the configured
Ollama model. He should acknowledge uncertainty, missing information, and the
lack of live sources instead of inventing answers. No claim of universal accuracy
or unlimited knowledge is made. Live Discord/Ollama testing is required after
deployment.

Basic identity questions now get a one-line introduction, with the cheeky reply suppressed when banter or swearing is disabled. Explicit identity questions still receive accurate answers. Bare keep-alive seconds are sent as JSON numbers to Ollama; negative duration strings also enable startup preload.

## Speaker and preference ownership

Dave's fictional favourites are stable and separate from each user's opt-in
profile: Airbus A350, Minecraft, chips, tea, purple, and 90s dance music.
Simple favourite questions, Harry identity confusion, and direct last-message
recall are handled locally with no inference. Plane/aircraft synonyms work
for personal profile recall. Third-person preference questions without a
clear owner ask for clarification rather than exposing other users' data.
Group-chat prompts identify Dave and the current speaker explicitly; prior
model replies are not authoritative facts. No storage schema change.

## Conversation and group features

- Research answers normally show the validated answer text, without a list of
  links. Say "Dave, sources?" to get your own last research answer's receipts
  (30 minutes, same channel/user), request "with sources", or use /research
  with sources=true. The existing evidence validator and provider opt-in
  remain unchanged; hiding links never makes unverified output valid.
- Group quiz: "Dave start group quiz", "Dave quiz answer A/B/C", "Dave quiz
  leaderboard", "Dave quiz skip" and "Dave quiz stop". Five rounds, first correct
  answer gets a point, one guess per person each round. Only the host can skip
  or stop. Scores are in memory, expire after inactivity, and do not persist
  across restarts. Other channels and ordinary conversations aren't affected.
- DAVE_ADDRESS_ONLY=true optionally restricts regular chat replies to Dave
  name prefixes, leading mentions and replies to Dave. Default false keeps
  the existing dedicated bot-channel behaviour.
- Additional context follow-up patterns (e.g. "explain that further", "give me
  an example of that") and local speed/distance arithmetic with constant-speed
  assumptions, plus additional unit aliases. Not suitable for operational
  aviation planning.

## Dave 5.0
See [DAVE5.md](DAVE5.md) for private older-history recall, opt-in second-pass
review and spontaneous gaming banter, optional media commands, consent and
resource limits, deployment and rollback.
