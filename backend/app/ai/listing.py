"""Seller listing assistant: rough notes -> a draft title, description, category and tags.

The model only reformats what the seller wrote; the prompt forbids inventing specifications. Output
is validated, the category must be one that exists, and if the model is unavailable a plain rule-based
draft is returned (labelled as such) so the form never blocks.
"""

import logging
import re

from pydantic import BaseModel, Field, field_validator

from app.ai.base import AIUnavailable, complete_json
from app.services.catalogue import STOPWORDS

log = logging.getLogger("ai.listing")


class ListingDraft(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    description: str = Field(min_length=1, max_length=1500)
    category: str | None = None
    tags: list[str] = Field(default_factory=list, max_length=10)
    specs: dict[str, str] = Field(default_factory=dict, max_length=10)

    @field_validator("tags")
    @classmethod
    def _tags(cls, v):
        return [t.strip().lower()[:30] for t in v if t.strip()][:8]

    @field_validator("specs")
    @classmethod
    def _specs(cls, v):
        return {str(k).strip()[:40]: str(x).strip()[:80] for k, x in v.items() if str(k).strip() and str(x).strip()}


def _system(categories: list[str]) -> str:
    return (
        "You help a seller write a marketplace listing from rough notes. Use ONLY facts stated in the "
        "notes: never invent materials, dimensions, age, brand, condition or accessories. 'title' is "
        "at most 70 characters, plain and specific. 'description' is 2 to 4 clear sentences in a neutral "
        "tone, no hype. 'tags' are 3 to 6 lowercase keywords. 'specs' lists only specifications that the "
        "notes actually state (name -> value); leave it empty otherwise. 'category' must be exactly one "
        "of: " + ", ".join(categories) + " - or null if none fits."
    )


def basic_draft(notes: str) -> dict:
    """Rule-based fallback: no model, no invention, just the seller's own words tidied up."""
    lines = [ln.strip(" -*•\t") for ln in notes.splitlines() if ln.strip(" -*•\t")]
    first = lines[0] if lines else notes.strip()
    title = first[:70].rstrip(" ,.;:").capitalize()
    body = " ".join(ln if ln.endswith((".", "!", "?")) else ln + "." for ln in lines)
    words = [w for w in re.findall(r"[a-z0-9]+", notes.lower()) if len(w) > 3 and w not in STOPWORDS]
    tags = list(dict.fromkeys(words))[:5]
    return {"title": title if len(title) >= 3 else "New listing", "description": body[:1500],
            "category": None, "tags": tags, "specs": {}}


async def draft_listing(notes: str, categories: list[dict]) -> dict:
    names = {c["name"].lower(): c for c in categories}
    try:
        d = await complete_json(
            "listing_draft",
            [{"role": "system", "content": _system([c["name"] for c in categories])},
             {"role": "user", "content": notes}],
            ListingDraft, max_tokens=600)
        draft, source = d.model_dump(), "ai"
    except AIUnavailable as e:
        log.info("listing draft falling back to rules: %s", e)
        draft, source = basic_draft(notes), "basic"
    cat = names.get((draft.get("category") or "").lower())  # an invented category is dropped
    draft["category"] = cat["name"] if cat else None
    return {"source": source, "category_id": cat["id"] if cat else None, **draft}
