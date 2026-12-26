# Dodgy Dave 5.4.3 — memory and character overhaul (candidate)

Based on main at 9856371b4df95713db1c098c70658254d1c80580, the combined
5.4.2 release (PR #24 with the #25 artwork/media integration). Staged only;
approval and a successful CI/container build are required before merging or
publishing. No change has been made to the running TrueNAS installation.

## Changes

- Flexible SQLite memory: familiar built-in fields plus up to 250 ordinary,
  non-sensitive custom labels per speaker/channel. Explicit saves accept
  natural personal statements and names in Unicode rather than only the
  Discord slash-command field list.
- Parses the reported `Dave remember this - by best friend is called tom`
  and ordinary variants of remember/best mate/bestie. Bounded spelling
  matching handles many label typos without modifying the saved value,
  guessing the person's name, or conflating ambiguous labels.
- Direct first-person recall before model or web routing, including saved names,
  best friends, custom topics, and existing preferences. Display-name fallback
  is explicitly labelled and never a fabricated saved name.
- New labels live in the existing `personal_facts` table under a separate
  `custom:` key namespace, in the same SQLite transactions and consent scope
  as existing preferences. No destructive migration or separate database.
  Deduplicate, replace explicitly, review privately, delete individual keys,
  forget recent exchanges, respect opt-out, and retain existing backup rotation.
- If an explicit single non-sensitive statement cannot be parsed, the existing
  local Ollama client may suggest a literal topic. It must return exact source
  evidence, with a topic actually present in the user text. The committed value
  is the original statement, not AI-generated personal facts. Timeout is bounded
  to 15 seconds. No external cloud calls, no second model, and no false success
  if validation or SQLite fails.
- Dave's deterministic fictional canon includes Harry (he/him/his), the
  named ChatGPT persona, their three children, Christmas gifts, milk/Tesco
  storyline and visual appearance. Harry helps with technology, coding,
  aviation, gaming and creative projects. Dave does not read Harry's private
  chats or claim either character is a real human.
- Character bedroom questions now get a consistent fictional privacy boundary.
  In casual contexts the £30 OnlyFans line is a joke, not a real account or
  payment request. Serious contexts get a neutral privacy reply. Ordinary
  shelving, hardware, rankings, bedroom decor and gender questions are not
  intended to trigger this joke.
- Separate public good-morning task at 09:00 Europe/London, with 768 distinct
  prewritten combinations on a deterministic rotation, one-hour catch-up
  window, no mass mentions and durable date/channel claims. Christmas Day
  remains reserved for the existing Christmas message/video. The existing
  subscription-based 08:00 private morning greeting is independent and unchanged.
- Configuration: DAVE_PUBLIC_MORNING_GREETING (default true),
  DAVE_PUBLIC_MORNING_TIME (09:00), DAVE_PUBLIC_MORNING_CHANNEL_ID (falls back
  to DAVE_CHRISTMAS_CHANNEL_ID then COMPLAINT_CHANNEL_ID). Missing or invalid
  target prevents sending. A missed/ambiguous network send is not automatically
  duplicated; after the catch-up window the bot waits for the next day.
- Previous lower-precision local NVIDIA model `nemotron-3.5-bolt:e2b` is
  again the default, 4096 context, four CPU threads, one concurrency slot.
  Q8 remains available with its existing six-thread profile. Existing explicit
  environment values win; users must change the TrueNAS app's model field.
- Docker includes the new module. Publishing is guarded to main and generates
  both latest and versioned dave-v5.4.3 tags from the real version. The PR
  validation workflow does not publish a release.

## Preserve and verify

Existing conversation continuity, Discord reply ownership, research, cloud
routing, calculator, media/vision/OCR, exact approved-artwork response,
selfies, gift photos, private notes, reminders, projects, games, diagnostics,
backups, and Christmas media code paths are retained. No existing assets have
been replaced or deleted.

Existing and new tests exercise these features with simulated Discord and
Ollama clients and temporary databases. See the PR test results and CI for
the exact test count. Actual NAS speed, live Discord message delivery, real
Ollama model semantics, and video/photo file availability require staging or
post-approval checks. No test can guarantee understanding every possible
human utterance; unsupported/sensitive/ambiguous requests are deliberately
not saved. Backups made before deletion can retain prior data and must be
managed separately. Memory is isolated per Discord user and channel, not
silently shared across channels.

## TrueNAS approval/cutover checklist (do not run before approval)

1. Confirm PR/CI success and image tag published:
   ghcr.io/lewisroper778-hash/complaintbot:dave-v5.4.3.
2. In the TrueNAS shell snapshot `Apps/dodgydave@before-v5.4.3`.
   Preserve the previous approved image with a local rollback tag.
3. Check the Ollama app's installed models, pulling the exact standard E2B
   model if necessary. Keep any existing Q8 model for comparison.
4. Update the ComplaintBot app image and set OLLAMA_MODEL to
   nemotron-3.5-bolt:e2b. Set OLLAMA_NUM_CTX=4096 and OLLAMA_NUM_THREADS=4;
   leave the existing /mnt/Apps/dodgydave:/data bind mount, Discord token,
   channel IDs, research/media settings, Christmas assets and all existing
   database files untouched.
5. Verify /botstatus version/models, /health, /memories, direct saved-name
   recall, new best-friend save/recall, a different user, screenshot recognition
   and private settings. Check ollama ps and docker stats during a real complex
   question. Test the public greeting in a designated staging channel.
6. If necessary, revert the image and model environment values. Do not roll
   back the ZFS dataset unless intentionally recovering from data loss and
   after considering new memories saved since the snapshot. The additive
   table/custom namespace uses the existing SQLite format.
