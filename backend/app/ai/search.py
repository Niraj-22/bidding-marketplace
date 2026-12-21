"""Natural-language search: "red leather sofa under 50k" -> structured filters + semantic match.

Pipeline (each stage degrades to the next, the user always gets results):
  1. LLM turns the sentence into validated JSON filters (category, price range, listing type) and
     the descriptive remainder ("red leather sofa").
  2. The remainder is embedded; SQL applies the filters and ranks by cosine distance (pgvector).
  3. If the LLM is down: the same, with price words parsed by regex  -> mode "semantic".
  4. If embeddings are down too: plain keyword search with regex price parsing -> mode "keyword".
"""

import logging
import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.ai.base import AIUnavailable, complete_json, get_embedder
from app.db import vector_literal
from app.services import catalogue

log = logging.getLogger("ai.search")

MAX_DISTANCE = 0.47  # measured: real matches score <= ~0.45, unrelated queries sit near 0.50


class ParsedQuery(BaseModel):
    keywords: str = Field(default="", max_length=200)
    category: str | None = None
    min_price: int | None = Field(default=None, ge=0)
    max_price: int | None = Field(default=None, ge=0)
    listing_type: Literal["fixed", "auction"] | None = None

    @field_validator("category", "listing_type", mode="before")
    @classmethod
    def _empty_to_none(cls, v):
        return None if v in ("", "null", "none", "any") else v


_NUM = r"([\d][\d,]*(?:\.\d+)?)\s*(k|thousand|lakh|lakhs|lac|l|m|million|crore|cr)?"
_CUR = r"(?:rs\.?|inr|₹)?\s*"
_MULT = {"k": 1_000, "thousand": 1_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000,
         "l": 100_000, "m": 1_000_000, "million": 1_000_000, "crore": 10_000_000, "cr": 10_000_000}


def _amount(num: str, unit: str | None) -> int:
    return int(float(num.replace(",", "")) * _MULT.get((unit or "").lower(), 1))


def parse_price_hints(q: str) -> tuple[int | None, int | None, str]:
    """Deterministic price extraction, used only when the LLM is unavailable."""
    lo = hi = None
    rest = q
    m = re.search(r"between\s+" + _CUR + _NUM + r"\s+(?:and|to|-)\s+" + _CUR + _NUM, q, re.I)
    if m:
        b = _amount(m.group(3), m.group(4))
        first = float(m.group(1).replace(",", ""))
        # "10-25k": a small first number borrows the second one's unit; "10,000 and 25k" does not
        a = _amount(m.group(1), m.group(2) or (m.group(4) if first < 1000 else None))
        lo, hi = min(a, b), max(a, b)
        rest = rest.replace(m.group(0), " ")
    else:
        m = re.search(r"(?:under|below|less than|upto|up to|max(?:imum)?|within|cheaper than)\s+"
                      + _CUR + _NUM, q, re.I)
        if m:
            hi = _amount(m.group(1), m.group(2))
            rest = rest.replace(m.group(0), " ")
        m = re.search(r"(?:over|above|more than|at least|min(?:imum)?|from)\s+" + _CUR + _NUM, q, re.I)
        if m:
            lo = _amount(m.group(1), m.group(2))
            rest = rest.replace(m.group(0), " ")
    return lo, hi, re.sub(r"\s+", " ", rest).strip()


def _system_prompt(categories: list[str]) -> str:
    return (
        "You convert a shopper's sentence into search filters for a catalogue. Prices are in Indian "
        "rupees: expand '50k' to 50000 and '2 lakh' to 200000. 'category' must be exactly one of: "
        + ", ".join(categories) + " - or null if unclear. 'listing_type' is 'auction' only if the "
        "shopper mentions bidding/auction, 'fixed' only if they say buy now/fixed price, else null. "
        "'keywords' is the descriptive part of the request (colour, material, item type) with "
        "price words removed. Never invent filters the sentence does not imply."
    )


async def parse_with_llm(q: str, categories: list[str]) -> ParsedQuery:
    parsed = await complete_json(
        "nl_search",
        [{"role": "system", "content": _system_prompt(categories)},
         {"role": "user", "content": q}],
        ParsedQuery, max_tokens=200,
    )
    if parsed.category and parsed.category.lower() not in {c.lower() for c in categories}:
        parsed.category = None  # an invented category is dropped, not trusted
    if parsed.min_price and parsed.max_price and parsed.min_price > parsed.max_price:
        parsed.min_price, parsed.max_price = parsed.max_price, parsed.min_price
    return parsed


async def nl_search(conn, q: str, limit: int = 12) -> dict:
    cats = await catalogue.categories(conn)
    cat_by_name = {c["name"].lower(): c["id"] for c in cats}
    notice = None

    # stage 1: understand the sentence
    try:
        parsed = await parse_with_llm(q, [c["name"] for c in cats])
        understood_by = "ai"
    except AIUnavailable as e:
        lo, hi, rest = parse_price_hints(q)
        parsed = ParsedQuery(keywords=rest or q, min_price=lo, max_price=hi)
        understood_by = "rules"
        notice = "AI is unavailable, so filters were read with simple rules."
        log.info("nl_search falling back to rules: %s", e)

    filters = dict(
        category_id=cat_by_name.get((parsed.category or "").lower()),
        min_price=parsed.min_price, max_price=parsed.max_price, listing_type=parsed.listing_type,
    )
    text = parsed.keywords.strip() or q

    # stage 2: rank
    mode = "semantic"
    try:
        vec = vector_literal(await get_embedder().embed_query(text))
        res = await catalogue.list_products(conn, embedding=vec, limit=limit * 2, **filters)
        items = [i for i in res["items"] if i.get("dist") is None or i["dist"] <= MAX_DISTANCE]
        res["items"] = items[:limit]
        res["total"] = len(items)
    except AIUnavailable as e:
        mode = "keyword"
        notice = "AI search is unavailable, showing keyword results."
        log.info("nl_search falling back to keywords: %s", e)
        res = await catalogue.list_products(conn, q=text, limit=limit, **filters)

    return {
        "mode": mode, "understood_by": understood_by, "notice": notice,
        "interpreted": {"keywords": text, "category": parsed.category, "min_price": parsed.min_price,
                        "max_price": parsed.max_price, "listing_type": parsed.listing_type},
        "items": res["items"], "total": res["total"],
    }
