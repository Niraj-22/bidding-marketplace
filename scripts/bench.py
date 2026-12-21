"""Compare model backends on the app's own structured-output tasks.

    uv run --project backend python scripts/bench.py groq ollama remote [--runs 1] [--out docs/benchmarks.md]

Targets (all OpenAI-compatible, configured by environment):
  groq    GROQ_API_KEY              model: BENCH_GROQ_MODEL   (default llama-3.3-70b-versatile)
  ollama  OLLAMA_BASE_URL           model: BENCH_OLLAMA_MODEL (default qwen2.5:3b-instruct)
  remote  BENCH_REMOTE_URL, BENCH_REMOTE_MODEL, BENCH_REMOTE_KEY  (e.g. vLLM/Ollama on a rented GPU)

Two tasks use the SAME prompts and schemas as the app (app.ai.search / app.ai.guidance):
  parse     natural-language query -> validated filters         (scored against labelled answers)
  guidance  comparables -> low/fair/high verdict with reasons   (scored against the statistics rule)
Metrics: JSON validity on the first try / after one repair round, p50 / p95 latency, accuracy.
"""

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

from app.ai import base, guidance, search  # noqa: E402
from app.ai.base import AIUnavailable, complete_json  # noqa: E402
from app.ai.openai_compat import PRESETS, OpenAICompatLLM  # noqa: E402

CATEGORIES = ["Electronics", "Furniture", "Fashion", "Watches & Jewellery", "Home & Kitchen",
              "Sports & Outdoors", "Books, Music & Collectibles"]

PARSE_CASES = [
    ("red leather sofa under 50k", dict(category="Furniture", max_price=50000)),
    ("laptop above 1 lakh", dict(min_price=100000)),
    ("cheap headphones below 5000", dict(category="Electronics", max_price=5000)),
    ("watch between 10000 and 30000", dict(category="Watches & Jewellery", min_price=10000, max_price=30000)),
    ("auction for a vintage guitar", dict(category="Books, Music & Collectibles", listing_type="auction")),
    ("buy now yoga mat", dict(category="Sports & Outdoors", listing_type="fixed")),
    ("silk saree for a wedding under 20k", dict(category="Fashion", max_price=20000)),
    ("something for my kitchen", dict(category="Home & Kitchen")),
    ("mountain bike under 2 lakh", dict(category="Sports & Outdoors", max_price=200000)),
    ("blue sofa", dict(category="Furniture", max_price=None, min_price=None)),
]

COMPS = [{"id": 101 + i, "title": f"Vintage watch #{i}", "kind": "finished auction", "price": p}
         for i, p in enumerate([30000, 32000, 34000, 36000, 38000])]
STATS = {"n": 5, "median": 34000, "p25": 32000, "p75": 36000, "min": 30000, "max": 38000}
GUIDANCE_CASES = [(18000, "low"), (26000, "low"), (33000, "fair"), (35000, "fair"),
                  (47000, "high"), (60000, "high")]


def targets() -> dict[str, dict]:
    return {
        "groq": dict(url=PRESETS["groq"]["base_url"], key=os.environ.get("GROQ_API_KEY", ""),
                     model=os.environ.get("BENCH_GROQ_MODEL", PRESETS["groq"]["model"]),
                     json_mode="object"),
        "ollama": dict(url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"), key="",
                       model=os.environ.get("BENCH_OLLAMA_MODEL", PRESETS["ollama"]["model"]),
                       json_mode="schema"),
        "remote": dict(url=os.environ.get("BENCH_REMOTE_URL", ""), key=os.environ.get("BENCH_REMOTE_KEY", ""),
                       model=os.environ.get("BENCH_REMOTE_MODEL", ""), json_mode="schema"),
    }


class Counting:
    """Wraps a provider to count model calls per task (1 call = valid first try)."""

    def __init__(self, inner):
        self.inner, self.name, self.model, self.calls = inner, inner.name, inner.model, 0

    async def complete(self, *a, **k):
        self.calls += 1
        return await self.inner.complete(*a, **k)


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


async def run_target(name: str, cfg: dict, runs: int) -> dict | None:
    if not cfg["url"] or not cfg["model"] or (name == "groq" and not cfg["key"]):
        print(f"[{name}] skipped: not configured")
        return None
    llm = Counting(OpenAICompatLLM(name, cfg["url"], cfg["model"], cfg["key"], cfg["json_mode"], 120.0))
    base._llm = llm
    out = {"model": cfg["model"], "tasks": {}}

    # Cold start: the first call may have to load the model into memory (slow on small machines).
    # Measure it once, with a generous timeout, so it does not pollute the per-task latencies.
    warm = OpenAICompatLLM(name, cfg["url"], cfg["model"], cfg["key"], cfg["json_mode"], 900.0)
    t0 = time.perf_counter()
    try:
        await warm.complete([{"role": "user", "content": "Reply with the single word: ok"}], max_tokens=5)
    except AIUnavailable as e:
        print(f"[{name}] unreachable: {e}")
        return None
    out["cold_start_s"] = time.perf_counter() - t0
    print(f"[{name}] cold start (first call): {out['cold_start_s']:.1f}s", flush=True)

    for task in ("parse", "guidance"):
        lat, first, repaired, failed, correct, total_fields = [], 0, 0, 0, 0, 0
        n = 0
        for _ in range(runs):
            cases = PARSE_CASES if task == "parse" else GUIDANCE_CASES
            for case in cases:
                n += 1
                llm.calls = 0
                t0 = time.perf_counter()
                try:
                    if task == "parse":
                        q, expected = case
                        got = await search.parse_with_llm(q, CATEGORIES)
                        for k, v in expected.items():
                            total_fields += 1
                            actual = getattr(got, k)
                            correct += (str(actual).lower() == str(v).lower()) if v is not None else actual is None
                    else:
                        current, expected_verdict = case
                        system, user = guidance.bid_prompts("Vintage Omega Seamaster Watch",
                                                            "Automatic vintage watch, serviced.",
                                                            current, 3, COMPS, STATS)
                        g = await complete_json("bench", [{"role": "system", "content": system},
                                                          {"role": "user", "content": user}],
                                                guidance.BidGuidance)
                        total_fields += 1
                        grounded = all(i in {c["id"] for c in COMPS} for i in g.comparable_ids)
                        correct += (g.verdict == expected_verdict) and grounded
                    first += llm.calls == 1
                    repaired += llm.calls > 1
                except AIUnavailable as e:
                    failed += 1
                    print(f"   [{name}/{task}] failed: {str(e)[:100]}")
                lat.append(time.perf_counter() - t0)
        out["tasks"][task] = {
            "n": n, "valid_first_try": first / n, "valid_after_repair": (first + repaired) / n,
            "failed": failed, "p50_s": statistics.median(lat), "p95_s": pct(lat, 0.95),
            "accuracy": (correct / total_fields) if total_fields else None,
        }
        t = out["tasks"][task]
        print(f"[{name}/{task}] n={n} first-try={t['valid_first_try']:.0%} "
              f"p50={t['p50_s']:.2f}s p95={t['p95_s']:.2f}s accuracy={t['accuracy']:.0%}", flush=True)
    return out


def table(results: dict) -> str:
    lines = ["| Backend | Model | Task | n | Valid JSON (1st try) | Valid (after repair) | p50 | p95 | Accuracy |",
             "|---|---|---|---|---|---|---|---|---|"]
    for name, r in results.items():
        for task, t in r["tasks"].items():
            lines.append(f"| {name} | `{r['model']}` | {task} | {t['n']} | {t['valid_first_try']:.0%} | "
                         f"{t['valid_after_repair']:.0%} | {t['p50_s']:.2f}s | {t['p95_s']:.2f}s | "
                         f"{t['accuracy']:.0%} |")
    cold = ", ".join(f"{n}: {r['cold_start_s']:.1f}s" for n, r in results.items())
    return "\n".join(lines) + f"\n\nCold start (first call, model load): {cold}"


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("targets", nargs="*", default=["groq", "ollama"])
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    cfgs = targets()
    results = {}
    for name in args.targets:
        r = await run_target(name, cfgs[name], args.runs)
        if r:
            results[name] = r
    if not results:
        sys.exit("nothing ran: configure at least one target (see the docstring)")
    md = table(results)
    print("\n" + md)
    if args.out:
        Path(args.out).write_text(
            "# Model benchmark\n\nSame prompts, schemas and scoring as the app; generated by "
            "`scripts/bench.py`.\n\n" + md + "\n\n```json\n" + json.dumps(results, indent=2) + "\n```\n",
            encoding="utf-8")
        print(f"\nwritten to {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
