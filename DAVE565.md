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
