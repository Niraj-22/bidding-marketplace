"""Keeps each product's embedding in sync with its text."""

from app.ai.base import get_embedder
from app.db import vector_literal


def product_text(p: dict) -> str:
    specs = "; ".join(f"{k}: {v}" for k, v in (p.get("specs") or {}).items())
    return (f"{p['title']}. Category: {p['category']}. Tags: {', '.join(p.get('tags') or [])}. "
            f"{p['description']} {specs}").strip()


_SELECT = """SELECT p.id, p.title, p.description, p.specs, p.tags, c.name AS category
             FROM products p JOIN categories c ON c.id = p.category_id"""


async def index_product(conn, product_id: int) -> None:
    row = await (await conn.execute(_SELECT + " WHERE p.id=%s", (product_id,))).fetchone()
    if not row:
        return
    await conn.commit()  # do not hold the read transaction open while embedding
    vec =(await get_embedder().embed_documents([product_text(row)]))[0]
    await conn.execute("UPDATE products SET embedding=%s::vector WHERE id=%s",
                       (vector_literal(vec), product_id))


async def index_all(conn, only_missing: bool = False) -> int:
    rows = await (await conn.execute(
        _SELECT + (" WHERE p.embedding IS NULL" if only_missing else "") + " ORDER BY p.id"
    )).fetchall()
    if not rows:
        return 0
    # End the read transaction before the slow part. Embedding can take a minute on a small host,
    # and an open transaction meanwhile holds table locks that block the demo reset's TRUNCATE.
    await conn.commit()
    vecs = await get_embedder().embed_documents([product_text(r) for r in rows])
    for r, v in zip(rows, vecs):
        await conn.execute("UPDATE products SET embedding=%s::vector WHERE id=%s",
                           (vector_literal(v), r["id"]))
    await conn.commit()
    return len(rows)
