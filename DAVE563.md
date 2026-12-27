# Dave 5.6.3 — Automatic encoding recognition

Retains 5.6.2's language translator, binary/hex/Base64 decoders and Base64 encoder.
A message containing only a recognizable encoded payload in Dave's configured
chat channel now automatically invokes the correct local tool, including when
address-only mode is enabled. Plain binary bytes, hexadecimal byte pairs or
contiguous strings, standard/URL-safe Base64, and encoding-tagged code fences
are supported; optional Dave name or Discord mention still works.

For unlabelled hex/Base64, the decoded data must be readable UTF-8 and the source
must have a recognizable encoding shape. Short or ambiguous numbers, ordinary
words, IDs, hashes and prose are not automatically converted. Use an explicit
conversion request or a binary/hex/base64 fenced code block for ambiguous data.
Decoded output stays literal and isolated from model inference and saved memory.
Translation remains an explicit request so ordinary multilingual chat is not
translated without being asked. No database migration or additional model.

## Rotating fictional selfies

The existing selfie stays first. Two new AI-generated portraits of Dave in
different outfits and settings (UK street and airport café) are bundled in the
Docker image. Explicit normal selfie requests, including "send me another
selfie", cycle through all three without invoking a model. The cycle restarts
when Dave restarts. An existing operator-supplied valid selfie remains the first
photo; invalid explicit paths do not silently fall back. New portraits are
recognised as approved fictional artwork, not as real-person identification.

## Discord reply targeting

A reply to another member is no longer treated as a message to Dave, even with
address-only mode disabled, automatic decoding enabled, spontaneous banter,
image attachments or a running-joke trigger. Actual Discord reply targets are
resolved before routing. Only an explicit Dave address/mention may override
the exclusion; replies to Dave and normal standalone messages continue to
work. Unresolved references fail closed unless Dave can identify his own
tracked message or is addressed directly. Ignored replies do not update memory,
cooldowns, inference, or the public exchange cache.

## Adult discussion

Frank, consensual adult sex and intercourse questions, sexual/anatomical
terminology, relationship questions and non-graphic adult jokes use a clean,
local primary-model prompt before personality routing. No fake OnlyFans joke
or Adam suffix is attached to these answers. The route never retrieves or saves
personal memories; explicit image requests and speculation about members'
intimate preferences are declined. Fictional personal bedroom lore and the
existing sensitive-memory rules remain unchanged. Small-model answers are not
clinical advice and may need verification.
