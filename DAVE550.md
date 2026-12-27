# Dave 5.5.0 — dual resident local models

This is an opt-in deployment; all single-model deployments retain their existing
model selection and stored SQLite data. No schema migration or memory reset is
needed. The models share one inference gate, one context budget and the same
existing conversation and personality pipeline. Deterministic tools still handle
exact arithmetic and memory controls without burning inference time.

## TrueNAS with Minecraft moved off-host

Stop the existing Dave app temporarily. Set these on the **Ollama app**, not
just ComplaintBot:

- RAM limit: 8192 MiB (verify actual room before proceeding)
- OLLAMA_MAX_LOADED_MODELS=2
- OLLAMA_NUM_PARALLEL=1
- OLLAMA_KEEP_ALIVE=-1
- OLLAMA_CONTEXT_LENGTH=4096

Pull `qwen3.5:2b` and retain `nemotron-3.5-bolt:e2b`. Stop/unload any other
runners. Use the Ollama API with identical runner options to the bot if preloading
manually, or let the bot preload automatically. Never expose Ollama publicly.

Set the following on **ComplaintBot**, preserving its existing token, URL, channel,
database mount and all other settings:

```env
OLLAMA_MODEL=qwen3.5:2b
OLLAMA_DEEP_MODEL=nemotron-3.5-bolt:e2b
DAVE_VISION_MODEL=qwen3.5:2b
OLLAMA_NUM_CTX=4096
OLLAMA_KEEP_ALIVE=-1
OLLAMA_PRELOAD=true
OLLAMA_CONCURRENCY=1
OLLAMA_NUM_THREADS=4
OLLAMA_GPU_LAYERS=0
OLLAMA_PRIMARY_LOAD_MIN_MIB=4096
OLLAMA_DEEP_LOAD_MIN_MIB=5632
DAVE_RESIDENT_VISION_MIN_MIB=1024
DAVE_CLOUD_ENABLED=false
```

The cloud flag is recommended for the local-only acceptance test, not mandatory
for deployment. Existing configured cloud/research features remain available
if separately enabled. Do not set concurrency >1 on this CPU. If the two models
do not fit, stop one or reduce model/context size rather than chasing eviction.
The startup warmer loads the larger estimated allocation first, checks host
headroom before every load, refuses to evict unrelated loaded models, and stops
automatically chasing an Ollama eviction. It rechecks every 120 seconds and
can restore after Ollama restarts. Thresholds are deliberately conservative
estimates, not exact memory forecasts. Vision on a loaded Qwen runner keeps the
runner resident; an unrelated vision model is still unloaded after use.

## Acceptance test

1. Confirm both models appear in `ollama ps` and keep-alive is indefinite.
2. Check `free -h` and `docker stats --no-stream` after warmup; leave at least
   1 GiB headroom and monitor a real image request. No swap exists on this NAS.
3. In the configured Discord channel, ask Dave to invent a slogan for a fictional
   library, then ask "Dave, which model answered that?" (Qwen, unless a
   deterministic feature handled it).
4. Ask "Dave, deep think: compare two database indexing strategies for a
   write-heavy workload." Ask which model answered it (Nemotron).
5. Attach a non-sensitive screenshot and ask "Dave, describe this image and read
   the text." Ask which model answered; Qwen should be reported if actual local
   vision succeeded. If OCR or artwork matching handled it, the route is
   reported as a bounded media tool instead. Do not use identifiable people,
   private information or secrets as a test image.
6. Check `ollama ps` again after both text and image calls and after a few
   minutes. Check /health or "Dave, show your diagnostics". Compare latency
   and prompt/output metrics, not just download size.
7. Confirm a known saved memory and follow-up conversation from the user still
   work; do not reset the memory database. Keep the previous image tag for
   rollback.

The two local models are not trained or modified by this update. They are routed
through the existing assistant and shared database. Actual speed and residency
must be measured on the NAS; mocked repository tests cannot prove hardware
performance or verify the live Discord application.
