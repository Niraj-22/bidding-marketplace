"""Offline-friendly product pictures: deterministic SVG placeholders, no internet needed.
Sellers can still paste real image URLs; seeded products use these."""

from html import escape

from fastapi import APIRouter, Depends, Response

from app.deps import get_conn

router = APIRouter(tags=["media"])

_GLYPHS = {
    "Electronics": "⌁", "Furniture": "▤", "Fashion": "◈", "Watches & Jewellery": "◷",
    "Home & Kitchen": "◒", "Sports & Outdoors": "◎", "Books & Collectibles": "▥",
}
_PALETTES = [("#1f3a5f", "#4d7ea8"), ("#3d2c4d", "#8e5ea2"), ("#16423c", "#3a9188"),
             ("#5b2a2a", "#c2594b"), ("#3b3b1f", "#a8a24d"), ("#24303f", "#6b8ba4")]


@router.get("/media/placeholder/{product_id}/{n}.svg")
async def placeholder(product_id: int, n: int, conn=Depends(get_conn)):
    row = await (await conn.execute(
        "SELECT p.title, c.name AS category FROM products p JOIN categories c ON c.id=p.category_id "
        "WHERE p.id=%s", (product_id,))).fetchone()
    title = row["title"] if row else "Item"
    category = row["category"] if row else ""
    a, b = _PALETTES[(product_id + n) % len(_PALETTES)]
    glyph = _GLYPHS.get(category, "◆")
    words, lines, line = title.split(), [], ""
    for w in words:
        if len(line) + len(w) + 1 > 22 and line:
            lines.append(line)
            line = w
        else:
            line = f"{line} {w}".strip()
    lines.append(line)
    text = "".join(
        f'<text x="400" y="{430 + i * 34}" text-anchor="middle" font-size="26" fill="#fff" '
        f'font-family="system-ui,sans-serif">{escape(t)}</text>' for i, t in enumerate(lines[:3])
    )
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">'
        f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{a}"/>'
        f'<stop offset="1" stop-color="{b}"/></linearGradient></defs>'
        '<rect width="800" height="600" fill="url(#g)"/>'
        f'<text x="400" y="330" text-anchor="middle" font-size="190" fill="#ffffff" opacity=".85">{glyph}</text>'
        f'{text}'
        f'<text x="400" y="560" text-anchor="middle" font-size="18" fill="#fff" opacity=".6" '
        f'font-family="system-ui,sans-serif">{escape(category)}</text></svg>'
    )
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})
