"""Streaming shopping assistant and the seller listing assistant (fake providers, no network)."""

import json

from conftest import make_fixed
from test_ai import FakeEmbedder, FakeLLM

from app import db
from app.ai import assistant, base, indexing, listing
from app.ai.base import AIUnavailable
from app.services import catalogue


class StreamLLM(FakeLLM):
    def __init__(self, *chunks, fail_after=None):
        super().__init__("")
        self.chunks, self.fail_after = chunks, fail_after

    async def stream(self, messages, **kw):
        self.last_messages = messages
        for i, c in enumerate(self.chunks):
            if self.fail_after is not None and i >= self.fail_after:
                raise AIUnavailable("connection dropped")
            yield c


async def collect(messages):
    events = []
    async for raw in assistant.answer_stream(messages):
        ev = dict(line.split(": ", 1) for line in raw.strip().split("\n") if ": " in line)
        events.append((ev["event"], json.loads(ev["data"])))
    return events


async def _stock(world):
    async with db.pool().connection() as conn:
        for title, desc, price in [("Red Leather Sofa", "Deep red leather three seater sofa", 46000),
                                   ("Oak Desk", "Height adjustable oak standing desk", 19000)]:
            await conn.execute("INSERT INTO products (seller_id, category_id, title, description, listing_type, price, stock)"
                               " VALUES (%s,2,%s,%s,'fixed',%s,3)", (world.seller, title, desc, price))
        await conn.commit()
        await indexing.index_all(conn)


async def test_answer_streams_tokens_then_verified_citations(world, monkeypatch):
    monkeypatch.setattr(base, "_embedder", FakeEmbedder())
    await _stock(world)
    sofa = None
    async with db.pool().connection() as conn:
        sofa = (await (await conn.execute("SELECT id FROM products WHERE title='Red Leather Sofa'")).fetchone())["id"]
    # the model cites a real item AND an invented one
    monkeypatch.setattr(base, "_llm", StreamLLM("Try the ", f"[#{sofa}] ", "red sofa, or [#99999] too."))
    ev = await collect([{"role": "user", "content": "red leather sofa"}])
    tokens = "".join(d["t"] for e, d in ev if e == "token")
    done = [d for e, d in ev if e == "done"][0]
    assert "red sofa" in tokens and len(ev) >= 4
    assert done["source"] == "ai" and done["cited"] == [sofa]            # 99999 is not verified
    assert sofa in [p["id"] for p in done["products"]] and 99999 not in [p["id"] for p in done["products"]]


async def test_model_only_ever_sees_retrieved_listings(world, monkeypatch):
    monkeypatch.setattr(base, "_embedder", FakeEmbedder())
    await _stock(world)
    llm = StreamLLM("ok")
    monkeypatch.setattr(base, "_llm", llm)
    await collect([{"role": "user", "content": "red leather sofa"}])
    system = llm.last_messages[0]["content"]
    assert "ITEMS:" in system and "Red Leather Sofa" in system and "[#" in system


async def test_model_down_still_returns_closest_matches(world, monkeypatch):
    monkeypatch.setattr(base, "_embedder", FakeEmbedder())
    await _stock(world)
    monkeypatch.setattr(base, "_llm", StreamLLM("x", fail_after=0))
    ev = await collect([{"role": "user", "content": "red leather sofa"}])
    done = [d for e, d in ev if e == "done"][0]
    assert done["source"] == "fallback" and done["products"] and done["cited"] == []
    assert any("not available" in d["t"] for e, d in ev if e == "token")


async def test_no_matches_says_so_without_calling_the_model(world, monkeypatch):
    monkeypatch.setattr(base, "_embedder", FakeEmbedder())  # empty catalogue
    llm = StreamLLM("should not be used")
    monkeypatch.setattr(base, "_llm", llm)
    ev = await collect([{"role": "user", "content": "spaceship"}])
    assert [e for e, _ in ev] == ["token", "done"] and getattr(llm, "last_messages", None) is None


# ---------------------------------------------------------------- listing assistant

CATS = [{"id": 1, "name": "Electronics"}, {"id": 2, "name": "Furniture"}]
NOTES = "old teak side table\n- two drawers\n- some scratches on top\nbought in 1990s"


async def test_listing_draft_uses_model_and_validates_category(monkeypatch):
    monkeypatch.setattr(base, "_llm", FakeLLM({
        "title": "Teak side table with two drawers", "description": "A teak side table with two drawers.",
        "category": "Furniture", "tags": ["Teak", " side table "], "specs": {"Drawers": "2"}}))
    d = await listing.draft_listing(NOTES, CATS)
    assert d["source"] == "ai" and d["category_id"] == 2 and d["tags"] == ["teak", "side table"]
    assert d["specs"] == {"Drawers": "2"}


async def test_listing_draft_drops_an_invented_category(monkeypatch):
    monkeypatch.setattr(base, "_llm", FakeLLM({"title": "Teak table", "description": "d", "category": "Spaceships"}))
    d = await listing.draft_listing(NOTES, CATS)
    assert d["category"] is None and d["category_id"] is None


async def test_listing_draft_falls_back_to_the_sellers_own_words(monkeypatch):
    monkeypatch.setattr(base, "_llm", FakeLLM(AIUnavailable("down")))
    d = await listing.draft_listing(NOTES, CATS)
    assert d["source"] == "basic" and d["title"].startswith("Old teak side table")
    assert "scratches on top" in d["description"] and d["specs"] == {} and d["category_id"] is None
    assert "teak" in d["tags"]


async def test_make_fixed_helper_still_importable():
    assert callable(make_fixed) and callable(catalogue.tokenize)


def test_citation_matcher_accepts_spaced_markers():
    assert assistant.CITE.findall("see [#6], [ #31 ], [#  9], \u3010#12\u3011 and (#7)") == ["6", "31", "9", "12", "7"]
