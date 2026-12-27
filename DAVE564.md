# Dave 5.6.4 — Context-aware translation

Preserves the 5.6.3 features. Translation now asks for natural meaning, idioms
and register rather than literal word conversion. Icelandic-to-English gets
small reusable contextual glossary hints for common idioms and ambiguous
words, not person-specific phrases.

Difficult languages (including Icelandic) and longer texts request one
independent second-model review. Qwen drafts, and the already-resident
Nemotron independently translates the original and checks missing terms or
literal idioms. The calls are sequential. Review is skipped if the other
model is not loaded, inference is queued, or host available RAM is below
768 MiB. A failed review preserves the first draft with an explicit label.
No extra model, cloud access, or saved history is used. Diagnostics identify
which models delivered the result.

Both models are small, so translations remain explicitly approximate even
after review; quality is not guaranteed for low-resource languages.
