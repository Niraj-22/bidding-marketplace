"""Offline-friendly product pictures: deterministic still-life "lot plates" drawn as SVG.

No internet and no photo library are needed, and every item still gets its own composition: arches,
domes, spheres and blocks standing on a table line, in muted tones that are shared per category so
the catalogue reads as a coherent set. Sellers can still paste real image URLs.
"""

import random
from html import escape

from fastapi import APIRouter, Depends, Response

from app.deps import get_conn

router = APIRouter(tags=["media"])

# (wall, table, [object tones]) per category family; chosen by category name, then by id.
_SETS = {
    "Electronics": ("#D7DDE2", "#C6CED5", ["#1F3447", "#6E8798", "#AEBCC6", "#0B8A6F"]),
    "Furniture": ("#DAE0DA", "#C9D1C9", ["#5C7566", "#9DB0A2", "#C8BFAE", "#1F3447"]),
    "Fashion": ("#E0DDD8", "#D0CCC5", ["#2A3B4C", "#8C9AA6", "#C9B9A3", "#B5532E"]),
    "Watches & Jewellery": ("#D5DCE1", "#C3CCD3", ["#16293C", "#5F7B8F", "#B7C4CC", "#C9A24B"]),
    "Home & Kitchen": ("#DCE1DD", "#CBD2CD", ["#47625A", "#8FA79E", "#D2CBBC", "#1F3447"]),
    "Sports & Outdoors": ("#D8DFDC", "#C7D0CC", ["#0F4C5C", "#5C8D89", "#A9C4BF", "#B5532E"]),
    "Books, Music & Collectibles": ("#DEDCD7", "#CFCCC5", ["#3B4A5A", "#8B97A3", "#C4B8A2", "#1F3447"]),
}
_DEFAULT = ("#DADFDD", "#C9D0CD", ["#1F3447", "#6E8798", "#AEBCC6", "#0B8A6F"])

INK = "#10273B"


def _shape(kind: str, cx: float, base: float, w: float, h: float, fill: str) -> str:
    """One object resting on the table line `base`, centred on cx."""
    shadow = (f'<ellipse cx="{cx + w * 0.08:.0f}" cy="{base + 10:.0f}" rx="{w * 0.62:.0f}" ry="13" '
              f'fill="{INK}" opacity=".13"/>')
    x0, x1 = cx - w / 2, cx + w / 2
    if kind == "arch":
        r = w / 2
        body = (f'<path d="M{x0:.0f} {base:.0f}V{base - h + r:.0f}A{r:.0f} {r:.0f} 0 0 1 {x1:.0f} '
                f'{base - h + r:.0f}V{base:.0f}Z" fill="{fill}"/>')
    elif kind == "dome":
        r = w / 2
        body = f'<path d="M{x0:.0f} {base:.0f}A{r:.0f} {r:.0f} 0 0 1 {x1:.0f} {base:.0f}Z" fill="{fill}"/>'
    elif kind == "sphere":
        r = w / 2
        body = f'<circle cx="{cx:.0f}" cy="{base - r:.0f}" r="{r:.0f}" fill="{fill}"/>'
    else:  # block
        body = f'<rect x="{x0:.0f}" y="{base - h:.0f}" width="{w:.0f}" height="{h:.0f}" rx="6" fill="{fill}"/>'
    return shadow + body


@router.get("/media/placeholder/{product_id}/{n}.svg")
async def placeholder(product_id: int, n: int, conn=Depends(get_conn)):
    row = await (await conn.execute(
        "SELECT p.title, c.name AS category FROM products p JOIN categories c ON c.id=p.category_id "
        "WHERE p.id=%s", (product_id,))).fetchone()
    title = row["title"] if row else "Item"
    category = row["category"] if row else ""
    wall, table, tones = _SETS.get(category, _DEFAULT)

    rng = random.Random(product_id * 7919 + n * 104729)
    base = 735 + rng.randint(-10, 10)
    kinds = ["arch", "dome", "sphere", "block"]
    rng.shuffle(kinds)
    picks = kinds[:3]
    order = [0, 1, 2]
    rng.shuffle(order)

    objs = []
    spots = [(rng.randint(300, 350), 1.0), (rng.randint(520, 570), 1.25), (rng.randint(700, 740), 0.8)]
    for slot, kind in zip(order, picks):
        cx, scale = spots[slot]
        w = rng.randint(150, 230) * scale
        h = rng.randint(220, 420) * scale
        objs.append((h, _shape(kind, cx, base, w, h, tones[rng.randrange(len(tones) - 1)])))
    # one small accent object so every plate has a single point of colour
    objs.append((0, _shape("sphere", rng.randint(150, 230), base, 70, 70, tones[3])))
    objs.sort(key=lambda o: -o[0])  # tall ones behind

    lot = f"Lot {product_id}" if n == 0 else f"Lot {product_id}.{n + 1}"
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000">'
        f'<rect width="1000" height="1000" fill="{wall}"/>'
        f'<rect y="{base}" width="1000" height="{1000 - base}" fill="{table}"/>'
        f'<rect y="{base}" width="1000" height="2" fill="{INK}" opacity=".18"/>'
        + "".join(o[1] for o in objs) +
        f'<text x="128" y="930" font-family="\'Bodoni Moda\',Didot,Georgia,serif" font-size="38" '
        f'font-style="italic" fill="{INK}" opacity=".78">{escape(lot)}</text>'
        f'<title>{escape(title)}</title></svg>'
    )
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=3600"})
