# Model benchmark

Same prompts, JSON schemas, validation and scoring as the app (`scripts/bench.py`). Measured on the
development laptop: Windows 11, **CPU-only** Docker (the Docker VM has 3.5 GB RAM; the laptop's GTX 1650 is not
used), model served by the `ollama` container from the `local-llm` profile. One run, so treat
the figures as indicative, not statistical.

| Backend | Model | Task | n | Valid JSON (1st try) | Valid (after repair) | p50 | p95 | Accuracy |
|---|---|---|---|---|---|---|---|---|
| ollama | `qwen2.5:3b-instruct` | parse | 10 | 100% | 100% | 5.25s | 22.24s | 55% |
| ollama | `qwen2.5:3b-instruct` | guidance | 6 | 83% | 83% | 29.76s | 43.62s | 40% |

Cold start (first call, model load): ollama: 12.5s

## Reading the numbers

- **Format is solved, judgement is not.** Schema-constrained decoding plus Pydantic validation gives valid JSON
  on the first try for every parse call. The guidance task failed once out of six: a dropped connection (`ReadError`, cause not diagnosed; most likely the
  memory-starved container) rather than malformed JSON. A 3B model still gets filters (55%) and the low/fair/high verdict (40%)
  wrong often. That is why the app validates, never trusts a citation it did not supply, and keeps deterministic
  fallbacks: for guidance the statistics rule matches the labelled verdict by construction, so on a small
  model the fallback is *more* accurate than the model.
- **Latency.** A cold model load is the dominant cost on CPU (126 s the first time in this environment, 12 s when the weights
  were already in the page cache); a warm structured call takes 5 s (short prompt) to ~30 s (long prompt with comparables).
  The app's 12 s request timeout therefore falls back for the long-prompt guidance call on this hardware. Fine for an offline
  demo of the pipeline, not for production.
- **Not measured here:** the hosted baseline (needs `GROQ_API_KEY`) and a 7-8B model on a GPU. Run them with
  `uv run --project backend python scripts/bench.py groq ollama remote --out docs/benchmarks.md`
  (see [runbook-self-hosted-model.md](runbook-self-hosted-model.md)). No numbers for them are claimed.
