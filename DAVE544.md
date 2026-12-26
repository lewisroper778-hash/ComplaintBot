# Dave 5.4.4 — bundled character media

This maintenance release builds directly on 5.4.3. The memory schema,
Ollama model defaults, greetings, Christmas video and existing behavior are
unchanged.

- The Docker image includes the approved selfie and Christmas-present images,
  JPEG-encoded for delivery, and a new 10-second silent AI-generated waving
  clip (H.264 MP4, 540×720, 670,989 bytes). We checked sampled frames for
  character consistency and a visible wave.
- In Discord ask “Dave, are you real?”, “Dave, wave at me”, or “Dave, send me
  a video of yourself”. Dave attaches the static clip with a truthful
  fictional-character disclosure rather than claiming to be human.
- Existing default /data images and videos take precedence when installed and
  within the permitted file type and size. The included assets are fallback
  files. Explicit non-default administrator paths are respected and missing
  files receive an honest explanation.
- Optional overrides (all max 8 MiB): `DAVE_SELFIE_PATH`,
  `DAVE_PRESENT_PATH`, and `DAVE_WAVE_VIDEO_PATH`. No user-submitted path
  can select an attachment. No model call, cloud generation or video encoding
  happens when someone asks Dave to wave.
- The two bundled JPEGs still match the existing approved-artwork fingerprints.
  The Discord avatar remains independently configured by the administrator.

After approval and successful image publication, edit ComplaintBot to image tag
`dave-v5.4.4`. Keep the existing /data mount, other app settings and NVIDIA
`nemotron-3.5-bolt:e2b` model unchanged. A dataset snapshot before upgrading
is recommended. No manual asset copying is needed. Roll back by switching
to the previous 5.4.3 image if necessary.

Validation: existing and new local regression tests cover the media, missing
files, overrides, artwork recognition and deterministic responses. Container
validation runs on the pull request; live Discord delivery requires the
existing app and Discord attachment permissions.
