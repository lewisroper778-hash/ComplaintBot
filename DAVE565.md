# Dave 5.6.5 — Natural translation requests

"Dave translate this [foreign text]", "translate: [text]", "can you translate
[text]" and "translate from Icelandic: [text]" now use the dedicated local
translator, with automatic language detection and English as the default
target. Existing explicitly specified targets still win. An empty request
asks for text instead of guessing; unsupported leading language directives
ask for clarification. The 5.6.4 glossary and second-model reviewer remain
active, subject to existing RAM and queue limits. No additional memory,
database migration or model installation.

## Original character ballad

An original 24-second instrumental ballad, The Empty Sofa, is bundled as a
small MP3. Direct requests to sing or play Dave's song return the attachment
without model inference, voice cloning, cloud calls, memory writes or a
personality suffix. Dave explicitly describes it as an instrumental, not
a sung performance or cover of an existing song. A valid operator-supplied
DAVE_SONG_PATH can replace the bundled instrumental; a missing explicit
override fails clearly. No extra RAM allocation or dependency.

## Corner comedy photo

The AI-generated, fully clothed fictional Dave comedy sketch photo is a separate
attachment, not part of the ordinary selfie rotation. Say "Dave, show me your
corner photo" or "Dave, send me your prostitution service photo". The response
explicitly identifies the premise as a joke, not a real service, and does not
solicit anyone, send prices or contact details, infer or save personal information.
The original filename is packaged in the container and recognisable as approved
fictional artwork. No model or external image request is made at runtime.

The revised corner photograph uses a more theatrical nightlife outfit and pose,
still fully clothed, with the same fictional comedy sign.

## Ogre gag

The paired "Shrek is love, Shrek is life" meme (including case, punctuation,
spacing, question forms and common spelling variants) receives exactly
"It’s all ogre now 😉". The fixed response uses neither inference nor memory
storage, and respects the human-to-human reply gate. Translation and conversion
requests retain their own routes.

## Expanded joke library

2,456 distinct joke strings, including the existing 16 originals, 40 standalone
dad jokes and 2,400 combination variants across 10 hand-written joke families.
Ask for a dad, dark, British, funny, tech or aviation joke. The dark category is
spooky and macabre absurdity, not jokes about real tragedies or individuals.
Each channel tracks used joke strings in memory, rotating without exact repeats
until the requested pool runs out; it resets on bot restart or channel-cache
eviction (32 channels maximum). No models, network, extra dependencies or SQLite
migration. This is a combinatorial library, not thousands of individually
hand-written punchlines.

Invited adult banter also uses a more natural, cheeky non-graphic tone in the
existing local adult discussion route, without changing private-information protections.

## Rotating account-specific banter

Adam receives one of 32 rotating comedic sign-offs at the end of ordinary
responses, instead of the old per-sentence suffix. Tom (username thomaswilk,
or configured numeric DAVE_TOM_USER_ID) receives one of 16 playful non-graphic
flirty sign-offs in casual chat when he invites it or has opted into banter.
Both cycles avoid immediate repetition, leave code/URLs and specialist
responses untouched, and respect stop requests and existing personal preferences.
No model calls or database migration are required.

## Word-count writing

Explicit requests such as "tell me a story about a cat in 500 words" now
parse the integer 500 without using an LLM, and select a standalone local
writing route rather than the short-chat persona. It uses up to four sequential
bounded passes, a 1,200-word per-request cap, an overall inference timeout,
existing CPU queue, context/token settings and RAM headroom checks.
The actual generated count is checked and a miss outside 5% (or any miss on an
explicit exact request) is labelled honestly. No automatic claims of precision.
Discord splits long replies into messages; persona sign-offs do not inflate
the requested text's word count. No new models or database migration.
