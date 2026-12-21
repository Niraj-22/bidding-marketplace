"""AI features with fake providers: structured-output validation, grounding, and every fallback.
No network is used; the fakes stand in for Groq/Ollama so each failure mode can be forced."""

import hashlib
import json
import math
import re

import pytest
from conftest import make_auction, make_fixed

from app import db
from app.ai import base, guidance, indexing, search, similar
from app.ai.base import AIUnavailable, complete_json


class FakeLLM:
    name, model = "fake", "fake-1"

    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = 0

    async def complete(self, messages, *, schema=None, temperature=0.1, max_tokens=700):
        self.calls += 1
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, str) else json.dumps(r)


class FakeEmbedder:
    """Deterministic bag-of-words vectors: texts sharing words are close, so the pgvector path can
    be tested without a model download."""

    name, model, dim = "fake", "bow-384", 384

    def _vec(self, text):
        v = [0.0] * 384
        for w in re.findall(r"[a-z0-9]+", text.lower()):
            v[int(hashlib.md5(w.encode()).hexdigest(), 16) % 384] += 1.0
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    async def embed_documents(self, texts):
        return [self._vec(t) for t in texts]

    async def embed_query(self, text):
        return self._vec(text)


@pytest.fixture
def llm(monkeypatch):
    def install(*replies):
        fake = FakeLLM(*replies)
        monkeypatch.setattr(base, "_llm", fake)
        return fake

    return install


@pytest.fixture
def embedder(monkeypatch):
    fake = FakeEmbedder()
    monkeypatch.setattr(base, "_embedder", fake)
    return fake


@pytest.fixture(autouse=True)
def _reset():
    yield
    base.reset_providers()


# ---------------------------------------------------------------- structured output

async def test_valid_json_passes_and_is_typed(llm):
    llm({"keywords": "red sofa", "category": "Furniture", "max_price": 50000})
    r = await complete_json("t", [{"role": "user", "content": "x"}], search.ParsedQuery)
    assert r.max_price == 50000 and r.category == "Furniture"


async def test_markdown_fenced_json_is_accepted(llm):
    llm('```json\n{"keywords": "sofa"}\n```')
    assert (await complete_json("t", [{"role": "user", "content": "x"}], search.ParsedQuery)).keywords == "sofa"


async def test_invalid_output_is_repaired_once(llm):
    fake = llm("not json at all", {"keywords": "sofa"})
    r = await complete_json("t", [{"role": "user", "content": "x"}], search.ParsedQuery)
    assert r.keywords == "sofa" and fake.calls == 2


async def test_output_that_breaks_the_schema_never_reaches_the_ui(llm):
    llm({"keywords": "sofa", "max_price": "lots", "listing_type": "barter"})
    with pytest.raises(AIUnavailable):
        await complete_json("t", [{"role": "user", "content": "x"}], search.ParsedQuery)


async def test_a_down_model_is_not_retried(llm):
    fake = llm(AIUnavailable("connection refused"))
    with pytest.raises(AIUnavailable):
        await complete_json("t", [{"role": "user", "content": "x"}], search.ParsedQuery)
    assert fake.calls == 1


def test_price_hint_parser():
    assert search.parse_price_hints("red leather sofa under 50k")[:2] == (None, 50000)
    assert search.parse_price_hints("laptop above 1.5 lakh")[:2] == (150000, None)
    assert search.parse_price_hints("watch between 10,000 and 25k")[:2] == (10000, 25000)
    assert search.parse_price_hints("chair below Rs. 12,500")[:2] == (None, 12500)
    assert search.parse_price_hints("blue sofa")[:2] == (None, None)


# ---------------------------------------------------------------- natural-language search

async def _catalogue(world):
    async with db.pool().connection() as conn:
        for title, desc, price in [
            ("Red Leather Sofa", "Deep red genuine leather three seater sofa", 46000),
            ("Premium Red Leather Sofa", "Red leather designer sofa with oak legs", 72000),
            ("Blue Fabric Sofa", "Blue woven fabric two seater sofa", 21000),
            ("Standing Desk", "Electric height adjustable oak desk", 19000),
        ]:
            await conn.execute(
                "INSERT INTO products (seller_id, category_id, title, description, listing_type, price, stock)"
                " VALUES (%s, 2, %s, %s, 'fixed', %s, 3)", (world.seller, title, desc, price))
        await conn.commit()


async def test_nl_search_semantic_path_applies_filters_and_ranks(world, llm, embedder):
    await _catalogue(world)
    async with db.pool().connection() as conn:
        assert await indexing.index_all(conn) == 4
    llm({"keywords": "red leather sofa", "category": "Furniture", "max_price": 50000})
    async with db.pool().connection() as conn:
        res = await search.nl_search(conn, "Red leather sofa under 50k")
    titles = [i["title"] for i in res["items"]]
    assert res["mode"] == "semantic" and res["understood_by"] == "ai"
    assert titles[0] == "Red Leather Sofa"           # best semantic match
    assert "Premium Red Leather Sofa" not in titles   # filtered out by price (72k > 50k)
    assert res["interpreted"]["max_price"] == 50000


async def test_invented_category_is_dropped(world, llm, embedder, monkeypatch):
    monkeypatch.setattr(search, "MAX_DISTANCE", 1.0)  # the bag-of-words fake has a different scale
    await _catalogue(world)
    async with db.pool().connection() as conn:
        await indexing.index_all(conn)
    llm({"keywords": "sofa", "category": "Spaceships"})
    async with db.pool().connection() as conn:
        res = await search.nl_search(conn, "sofa")
    assert res["interpreted"]["category"] is None and res["items"]


async def test_llm_down_falls_back_to_rules_but_keeps_semantic_ranking(world, llm, embedder):
    await _catalogue(world)
    async with db.pool().connection() as conn:
        await indexing.index_all(conn)
    llm(AIUnavailable("timeout"))
    async with db.pool().connection() as conn:
        res = await search.nl_search(conn, "red leather sofa under 50k")
    assert res["mode"] == "semantic" and res["understood_by"] == "rules" and res["notice"]
    assert [i["title"] for i in res["items"]][0] == "Red Leather Sofa"
    assert all(i["display_price"] <= 50000 for i in res["items"])


async def test_everything_down_falls_back_to_keyword_search(world, llm):
    await _catalogue(world)           # embeddings are disabled in the test environment
    llm(AIUnavailable("down"))
    async with db.pool().connection() as conn:
        res = await search.nl_search(conn, "red leather sofa under 50k")
    assert res["mode"] == "keyword" and res["notice"]
    titles = [i["title"] for i in res["items"]]
    assert titles[0] == "Red Leather Sofa"            # most matching words ranks first
    assert "Premium Red Leather Sofa" not in titles   # "under 50k" was still applied by the rules


# ---------------------------------------------------------------- similar items

async def test_similar_items_prefers_same_category_and_excludes_self(world, embedder):
    await _catalogue(world)
    elec = await make_fixed(world.seller, title="Red Phone Case Leather", price=300)  # category 1
    async with db.pool().connection() as conn:
        await conn.execute("UPDATE products SET description='red leather case' WHERE id=%s", (elec,))
        await indexing.index_all(conn)
        sofa = (await (await conn.execute("SELECT id FROM products WHERE title='Red Leather Sofa'")).fetchone())["id"]
        items = await similar.similar_items(conn, sofa)
    assert sofa not in [i["id"] for i in items]
    assert items[0]["title"] == "Premium Red Leather Sofa"          # same category, closest
    assert items[-1]["title"] == "Red Phone Case Leather"           # other category sorts last


# ---------------------------------------------------------------- price guidance

async def _closed_comps(world, prices):
    async with db.pool().connection() as conn:
        for i, price in enumerate(prices):
            pid = await make_auction(world.seller, title=f"Vintage watch {i}", start_in=-9999, end_in=-5)
            await conn.execute("UPDATE products SET status='closed_sold', current_bid=%s, leader_id=%s, "
                               "bid_count=1, stock=0 WHERE id=%s", (price, world.buyers[0], pid))
        await conn.commit()


async def test_guidance_statistics_fallback_is_computed_not_canned(world, llm):
    await _closed_comps(world, [30000, 32000, 34000, 36000, 38000])
    live = await make_auction(world.seller, title="Vintage watch live", starting=10000)
    llm(AIUnavailable("down"))
    async with db.pool().connection() as conn:
        low = await guidance.bid_guidance(conn, live)
        await conn.execute("UPDATE products SET current_bid=60000, leader_id=%s, bid_count=1 WHERE id=%s",
                           (world.buyers[0], live))
        await conn.commit()
        high = await guidance.bid_guidance(conn, live)
    assert low["source"] == "statistics" and low["verdict"] == "low"
    assert high["verdict"] == "high" and "60000" in " ".join(high["reasoning"])
    assert low["stats"]["median"] == 34000 and len(low["comparables"]) == 5


async def test_guidance_uses_model_when_grounded(world, llm):
    await _closed_comps(world, [30000, 32000, 34000, 36000])
    live = await make_auction(world.seller, title="Vintage watch live", starting=33000)
    ids = [r["id"] for r in await _all("SELECT id FROM products WHERE status='closed_sold'")]
    llm({"verdict": "fair", "suggested_max_bid": 36000, "reasoning": ["33000 sits near the 34000 median."],
         "comparable_ids": ids[:2]})
    async with db.pool().connection() as conn:
        g = await guidance.bid_guidance(conn, live)
    assert g["source"] == "ai" and g["verdict"] == "fair" and g["suggested_max_bid"] == 36000


async def test_guidance_rejects_a_model_that_cites_unknown_comparables(world, llm):
    await _closed_comps(world, [30000, 32000, 34000, 36000])
    live = await make_auction(world.seller, title="Vintage watch live", starting=33000)
    llm({"verdict": "low", "reasoning": ["cheap!"], "comparable_ids": [987654]})
    async with db.pool().connection() as conn:
        g = await guidance.bid_guidance(conn, live)
    assert g["source"] == "statistics"  # the hallucinated citation was refused


async def test_start_price_guidance_falls_back_to_a_fraction_of_the_median(world, llm, embedder):
    await _closed_comps(world, [30000, 32000, 34000, 36000])
    llm(AIUnavailable("down"))
    async with db.pool().connection() as conn:
        g = await guidance.start_price_guidance(conn, title="Vintage watch", description="old", category_id=1)
    assert g["source"] == "statistics" and g["suggested_start"] == 18000 and g["stats"]["median"] == 33000


async def _all(sql):
    async with db.pool().connection() as conn:
        return await (await conn.execute(sql)).fetchall()


# ---------------------------------------------------------------- provider request shape

async def test_reasoning_model_gets_low_effort_and_token_headroom(monkeypatch):
    import httpx

    from app.ai.openai_compat import OpenAICompatLLM

    seen = {}

    async def fake_post(self, url, json=None, headers=None):
        seen.update(json)
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"choices": [{"message": {"content": "{}"}}]})

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)
    llm = OpenAICompatLLM("groq", "http://x", "openai/gpt-oss-120b", "k", "object", 5)
    await llm.complete([{"role": "user", "content": "hi"}], schema={"type": "object"}, max_tokens=200)
    assert seen["reasoning_effort"] == "low" and seen["max_tokens"] >= 1500
    assert seen["response_format"] == {"type": "json_object"}
    seen.clear()
    plain = OpenAICompatLLM("ollama", "http://x", "qwen2.5:3b-instruct", "", "schema", 5)
    await plain.complete([{"role": "user", "content": "hi"}], max_tokens=200)
    assert "reasoning_effort" not in seen and seen["max_tokens"] == 200


async def test_comparables_exclude_unrelated_items_and_top_up_with_flagged_weak_ones(world, embedder, monkeypatch):
    from app.ai import guidance as g
    from app.ai.guidance import find_comparables

    monkeypatch.setattr(g, "CROSS_CATEGORY_MAX_DISTANCE", 0.75)  # the bag-of-words fake has its own scale
    from app.db import vector_literal

    async with db.pool().connection() as conn:
        async def closed(title, desc, price, cat):
            await conn.execute(
                "INSERT INTO products (seller_id, category_id, title, description, listing_type, starting_price,"
                " min_increment, start_at, end_at, status, current_bid, leader_id, bid_count, stock)"
                " VALUES (%s,%s,%s,%s,'auction',100,10, now()-interval '9 days', now()-interval '2 days',"
                " 'closed_sold', %s, %s, 1, 0)", (world.seller, cat, title, desc, price, world.buyers[0]))

        await closed("Vintage steel watch", "vintage steel automatic watch serviced", 18000, 1)
        await closed("Vintage gold watch", "vintage gold automatic watch serviced", 36000, 1)
        await closed("Garden spade", "forged steel garden spade with oak handle", 900, 1)   # same category, unrelated
        await closed("Red leather sofa", "red leather three seater sofa with oak legs", 46000, 2)  # other category
        await conn.commit()
        await indexing.index_all(conn)
        vec = vector_literal(await embedder.embed_query("vintage steel automatic watch serviced"))
        comps = await find_comparables(conn, category_id=1, vec=vec, exclude_id=None)
    titles = [c["title"] for c in comps]
    assert "Red leather sofa" not in titles                     # unrelated and in another category
    assert titles[:2] == ["Vintage steel watch", "Vintage gold watch"]
    spade = next(c for c in comps if c["title"] == "Garden spade")
    assert spade["weak"] is True                                # topped up to 3, flagged as weak
    assert not any(c["weak"] for c in comps[:2])
