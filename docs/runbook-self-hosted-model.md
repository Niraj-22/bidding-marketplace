# Runbook: prove the open-source model path on a rented GPU (~30 min, under $3)

Goal: run a stronger open model (7-8B) than a laptop can, point the app and `scripts/bench.py`
at it by configuration only, and put the numbers in the README. The laptop path
(`docker compose --profile local-llm up`) remains the offline proof.

## 1. Rent a GPU
RunPod, Vast.ai or Lambda: any 16-24 GB GPU (RTX A4000/3090/4090). Use the `ollama/ollama` image (or the
RunPod "Ollama" template). Expose TCP/HTTP port **11434** and set the environment variable
`OLLAMA_HOST=0.0.0.0`.

## 2. Pull models on the box
```bash
ollama pull qwen2.5:7b-instruct      # chat / structured output
ollama pull all-minilm               # 384-dim embeddings (only if you want embeddings remote too)
curl http://localhost:11434/v1/models
```
(Alternative: vLLM, `vllm serve Qwen/Qwen2.5-7B-Instruct --max-model-len 4096 --api-key <key>`.)

## 3. Benchmark from your laptop
```bash
export BENCH_REMOTE_URL=https://<pod-id>-11434.proxy.runpod.net/v1   # whatever URL the provider gives
export BENCH_REMOTE_MODEL=qwen2.5:7b-instruct
export GROQ_API_KEY=...                       # the hosted baseline
uv run --project backend python scripts/bench.py groq ollama remote --runs 2 --out docs/benchmarks.md
```
(`ollama` = the laptop container from the `local-llm` profile; start it first.) Commit `docs/benchmarks.md`.

## 4. (Optional) run the demo against it
In `.env`:
```
LLM_PROVIDER=openai_compat
LLM_BASE_URL=https://<pod-id>-11434.proxy.runpod.net/v1
LLM_MODEL=qwen2.5:7b-instruct
```
`docker compose up -d api`, then `GET /api/ai/status` should report `openai_compat` and that model.

## 5. Shut it down
**Terminate the pod** as soon as you have the numbers. The endpoint is unauthenticated Ollama:
do not leave it running, and do not put its URL in the repo.
