"""Demo data: 7 categories, 34 live listings (20 fixed price, 14 auctions) plus 10 finished
auctions that give the price-guidance feature real comparables, 3 test users and ghost bidders.

    python -m app.seed            # seed if the database is empty
    python -m app.seed --reset    # wipe and re-seed (fresh auction end times for a new demo)

Four auctions end 3-9 minutes after seeding so the whole flow can be tested live.
"""

import asyncio
import json
import logging
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app import db
from app.security import hash_password

log = logging.getLogger("seed")

# Real photographs (openly licensed, see /credits) are attached by listing title. Titles are matched in
# order, so a more specific entry must come before a general one. A listing with no matching photo,
# or a photo that was never downloaded, keeps the generated placeholder.
PHOTO_BY_TITLE = [
    ("Wireless Headphones", "headphones"), ("Mechanical Keyboard", "keyboard"), ("4K IPS Monitor", "monitor"),
    ("Bluetooth Speaker", "speaker"), ("GaN Charger", "charger"), ("Red Leather Three-Seater", "red-sofa"),
    ("Teak Dining Table", "dining-table"), ("Mesh Office Chair", "office-chair"), ("Walnut Bookshelf", "bookshelf"),
    ("Leather Jacket", "leather-jacket"), ("Silk Saree", "saree"), ("Canvas Sneakers", "canvas-sneakers"),
    ("Cast Iron Skillet", "skillet"), ("Espresso Machine", "espresso"), ("Air Fryer", "air-fryer"),
    ("Road Bike Helmet", "bike-helmet"), ("Yoga Mat", "yoga-mat"), ("Dumbbell", "dumbbells"),
    ("Sherlock Holmes", "sherlock-book"), ("Chess Set", "chess-set"),
    ("Omega Seamaster", "omega-watch"), ("Seiko Automatic", "omega-watch"), ("Omega De Ville", "omega-watch"),
    ("First-Edition Novel", "first-edition"), ("Gaming Laptop", "gaming-laptop"),
    ("Mid-Century Armchair", "armchair"), ("Teak Mid-Century Lounge Chair", "armchair"),
    ("Diamond Solitaire Ring", "diamond-ring"), ("Brass Telescope", "telescope"),
    ("Limited-Edition Sneakers", "sneakers"), ("Acoustic Guitar", "guitar"), ("Persian Rug", "rug"),
    ("Wool Rug", "rug"), ("Mountain Bike", "mountain-bike"), ("Chesterfield Sofa", "chesterfield"),
    ("Smartwatch", "smartwatch"), ("Silver Tea Set", "tea-set"), ("Stamp Collection", "stamps"),
]
_MANIFEST_PATH = Path(__file__).with_name("photo_manifest.json")
PHOTO_COUNTS: dict[str, int] = json.loads(_MANIFEST_PATH.read_text()) if _MANIFEST_PATH.exists() else {}


def photo_urls(title: str) -> list[str]:
    for needle, slug in PHOTO_BY_TITLE:
        if needle.lower() in title.lower():
            return [f"/photos/{slug}-{i}.jpg" for i in range(PHOTO_COUNTS.get(slug, 0))]
    return []

TEST_USERS = [
    ("admin@market.dev", "Asha Admin", "Admin123!", "admin"),
    ("rohit@market.dev", "Rohit Sharma", "Buyer123!", "buyer"),
    ("meera@market.dev", "Meera Shah", "Buyer123!", "buyer"),
]
GHOSTS = ["Anil Verma", "Priya Nair", "Sanjay Rao", "Divya Menon", "Karan Singh", "Farah Khan"]

CATEGORIES = ["Electronics", "Furniture", "Fashion", "Watches & Jewellery", "Home & Kitchen",
              "Sports & Outdoors", "Books, Music & Collectibles"]

# kind=fixed: price, stock.  kind=auction: start, inc, [reserve], [buy_now], ends (minutes from now),
# bids = ghost bids (by GHOSTS index) in ascending order.  kind=closed: final price + bid ladder.
CATALOGUE = [
    # ------------------------------------------------------------ fixed price
    dict(cat="Electronics", title="Noise-Cancelling Wireless Headphones", price=8999, stock=25,
         desc="Over-ear Bluetooth headphones with adaptive noise cancelling, 30-hour battery and "
              "a comfortable memory-foam fit. Folds flat into the included hard case.",
         specs={"Battery": "30 h", "Connectivity": "Bluetooth 5.3", "Weight": "250 g"},
         tags=["audio", "headphones", "wireless", "travel"]),
    dict(cat="Electronics", title="Mechanical Keyboard, Hot-Swappable 75%", price=5499, stock=12,
         desc="Compact 75% mechanical keyboard with hot-swappable switches, PBT keycaps and an "
              "aluminium case. Wired or Bluetooth. Great for typing and gaming.",
         specs={"Layout": "75%", "Switches": "Linear, hot-swap", "Case": "Aluminium"},
         tags=["keyboard", "mechanical", "gaming", "desk"]),
    dict(cat="Electronics", title="27-inch 4K IPS Monitor", price=24999, stock=6,
         desc="Colour-accurate 4K IPS display with USB-C power delivery, 99% sRGB and a height "
              "adjustable stand. Ideal for design work and coding.",
         specs={"Size": "27 in", "Resolution": "3840x2160", "Ports": "USB-C 65W, HDMI, DP"},
         tags=["monitor", "4k", "display", "office"]),
    dict(cat="Electronics", title="Portable Bluetooth Speaker, Waterproof", price=2999, stock=40,
         desc="Rugged IP67 speaker with 360-degree sound and 12 hours of playtime. Floats on water "
              "and pairs with a second speaker for stereo.",
         specs={"Rating": "IP67", "Battery": "12 h", "Weight": "540 g"},
         tags=["audio", "speaker", "outdoor", "bluetooth"]),
    dict(cat="Electronics", title="USB-C 100W GaN Charger", price=1799, stock=60,
         desc="Pocket-sized 100W GaN charger with three ports. Charges a laptop, phone and tablet "
              "together at full speed.",
         specs={"Output": "100 W", "Ports": "2x USB-C, 1x USB-A"}, tags=["charger", "usb-c", "travel"]),
    dict(cat="Furniture", title="Red Leather Three-Seater Sofa", price=46000, stock=2,
         desc="Deep red genuine-leather sofa on a kiln-dried hardwood frame with high-resilience "
              "foam cushions. Stitched armrests, solid wood legs, and a rich colour that deepens "
              "with age.",
         specs={"Material": "Genuine leather", "Seats": "3", "Colour": "Red", "Width": "210 cm"},
         tags=["sofa", "red", "leather", "living room"]),
    dict(cat="Furniture", title="Solid Teak Dining Table, 6-Seater", price=38500, stock=3,
         desc="Hand-finished solid teak dining table with a natural oil finish and tapered legs. "
              "Seats six comfortably and ages beautifully.",
         specs={"Material": "Solid teak", "Seats": "6", "Length": "180 cm"},
         tags=["table", "dining", "teak", "wood"]),
    dict(cat="Furniture", title="Ergonomic Mesh Office Chair", price=12499, stock=15,
         desc="Breathable mesh back with adjustable lumbar support, 4D armrests and a synchronised "
              "tilt. Rated for eight-hour workdays.",
         specs={"Back": "Mesh", "Adjustments": "Lumbar, 4D arms, tilt", "Max load": "130 kg"},
         tags=["chair", "office", "ergonomic"]),
    dict(cat="Furniture", title="Walnut Bookshelf, 5 Tier", price=7999, stock=10,
         desc="Open five-tier bookshelf in walnut veneer with a steel frame. Anchors to the wall "
              "for safety and holds up to 20 kg per shelf.",
         specs={"Material": "Walnut veneer, steel", "Height": "180 cm", "Tiers": "5"},
         tags=["bookshelf", "storage", "walnut"]),
    dict(cat="Fashion", title="Men's Full-Grain Leather Jacket, Brown", price=9999, stock=8,
         desc="Classic biker-style jacket in full-grain brown leather with a quilted lining and "
              "YKK zips. Develops a worn-in patina over time.",
         specs={"Material": "Full-grain leather", "Colour": "Brown", "Sizes": "S-XXL"},
         tags=["jacket", "leather", "menswear"]),
    dict(cat="Fashion", title="Women's Silk Saree, Banarasi Red", price=14500, stock=4,
         desc="Handwoven Banarasi silk saree in deep red with gold zari borders, supplied with an "
              "unstitched blouse piece. Ideal for weddings and festivals.",
         specs={"Fabric": "Pure silk", "Colour": "Red & gold", "Length": "6.3 m"},
         tags=["saree", "silk", "wedding", "ethnic"]),
    dict(cat="Fashion", title="Canvas Sneakers, Unisex", price=1999, stock=50,
         desc="Everyday low-top canvas sneakers with a cushioned insole and vulcanised rubber sole. "
              "Machine washable.",
         specs={"Upper": "Cotton canvas", "Sizes": "UK 5-12"}, tags=["shoes", "sneakers", "casual"]),
    dict(cat="Home & Kitchen", title="Cast Iron Skillet 12-inch", price=2499, stock=20,
         desc="Pre-seasoned cast iron skillet that goes from stove to oven to campfire. Excellent "
              "heat retention for searing and baking.",
         specs={"Diameter": "12 in", "Material": "Cast iron", "Weight": "3.2 kg"},
         tags=["cookware", "skillet", "cast iron"]),
    dict(cat="Home & Kitchen", title="Espresso Machine, 15-bar", price=18999, stock=7,
         desc="Semi-automatic espresso machine with a 15-bar pump, steam wand and a 1.5 litre "
              "removable tank. Makes cafe-style espresso, cappuccino and latte at home.",
         specs={"Pressure": "15 bar", "Tank": "1.5 L", "Power": "1350 W"},
         tags=["coffee", "espresso", "appliance"]),
    dict(cat="Home & Kitchen", title="Air Fryer 5L", price=6499, stock=18,
         desc="Five-litre digital air fryer with eight presets. Cooks crisp food with up to 90% "
              "less oil and has a dishwasher-safe basket.",
         specs={"Capacity": "5 L", "Power": "1700 W", "Presets": "8"},
         tags=["airfryer", "appliance", "kitchen"]),
    dict(cat="Sports & Outdoors", title="Carbon Fibre Road Bike Helmet", price=4299, stock=14,
         desc="Lightweight in-mould helmet with carbon reinforcement, 22 vents and a magnetic "
              "buckle. Meets EN 1078 safety standard.",
         specs={"Weight": "230 g", "Vents": "22", "Standard": "EN 1078"},
         tags=["cycling", "helmet", "safety"]),
    dict(cat="Sports & Outdoors", title="Yoga Mat 6mm, Non-Slip", price=1299, stock=70,
         desc="Six millimetre cushioned yoga mat with a textured non-slip surface and a carry "
              "strap. Free of PVC.",
         specs={"Thickness": "6 mm", "Size": "183x61 cm"}, tags=["yoga", "fitness", "mat"]),
    dict(cat="Sports & Outdoors", title="Adjustable Dumbbell Set 24kg", price=9499, stock=9,
         desc="Pair of adjustable dumbbells that replace twelve sets of weights. Dial changes the "
              "load from 2 to 24 kg in a second.",
         specs={"Range": "2-24 kg each", "Increments": "2 kg"}, tags=["gym", "weights", "fitness"]),
    dict(cat="Books, Music & Collectibles", title="Complete Sherlock Holmes, Illustrated Hardcover",
         price=1899, stock=22,
         desc="All 56 stories and four novels in one clothbound hardcover with period "
              "illustrations. A gift-worthy edition.",
         specs={"Pages": "1,300", "Binding": "Clothbound hardcover"}, tags=["book", "mystery", "classic"]),
    dict(cat="Books, Music & Collectibles", title="Vintage-Style Chess Set, Hand-Carved", price=6999,
         stock=5,
         desc="Hand-carved sheesham wood chess pieces with a folding inlaid board and velvet-lined "
              "storage. Weighted pieces for a satisfying feel.",
         specs={"Material": "Sheesham wood", "Board": "Folding, inlaid", "King height": "9 cm"},
         tags=["chess", "game", "wood", "gift"]),

    # ------------------------------------------------------------ live auctions (end in minutes)
    dict(cat="Watches & Jewellery", title="Vintage Omega Seamaster Watch (1968)", kind="auction",
         start=25000, inc=500, reserve=40000, ends=4,
         desc="Automatic Omega Seamaster from 1968 with its original dial, recently serviced and "
              "keeping excellent time. Comes with a period leather strap and a service receipt.",
         specs={"Year": "1968", "Movement": "Automatic", "Case": "35 mm steel", "Condition": "Very good"},
         tags=["watch", "vintage", "omega", "automatic"], bids=[(0, 25000), (3, 26000), (1, 28500)]),
    dict(cat="Books, Music & Collectibles", title="Signed First-Edition Novel, 1952", kind="auction",
         start=5000, inc=250, reserve=8000, ends=6,
         desc="First edition hardcover, signed by the author on the title page. Dust jacket has "
              "light edge wear; binding tight and pages clean.",
         specs={"Year": "1952", "Edition": "First", "Signed": "Yes", "Condition": "Very good"},
         tags=["book", "first edition", "signed", "rare"], bids=[(4, 5000), (2, 5500)]),
    dict(cat="Electronics", title="Gaming Laptop RTX 4070, Open Box", kind="auction",
         start=60000, inc=1000, buy_now=95000, ends=8,
         desc="16-inch gaming laptop with RTX 4070, 32 GB RAM and a 1 TB NVMe drive. Open box, "
              "barely used, with the original charger and warranty card.",
         specs={"GPU": "RTX 4070", "RAM": "32 GB", "Storage": "1 TB NVMe", "Screen": "16 in 165 Hz"},
         tags=["laptop", "gaming", "rtx", "open box"], bids=[(5, 60000), (0, 62000)]),
    dict(cat="Furniture", title="Mid-Century Armchair, Tan Leather", kind="auction",
         start=9000, inc=500, ends=9.5,
         desc="Mid-century lounge armchair in tan leather on a teak frame. Original upholstery "
              "with a pleasing patina and no tears.",
         specs={"Style": "Mid-century", "Material": "Leather, teak", "Colour": "Tan"},
         tags=["armchair", "leather", "mid-century", "vintage"], bids=[(3, 9000)]),

    # ------------------------------------------------------------ longer auctions
    dict(cat="Watches & Jewellery", title="Diamond Solitaire Ring, 0.5 ct", kind="auction", featured=True,
         start=45000, inc=1000, reserve=70000, ends=6 * 60,
         desc="18k white gold solitaire with a 0.5 carat round brilliant diamond, VS2 clarity, "
              "G colour. Comes with its certificate and a presentation box.",
         specs={"Metal": "18k white gold", "Stone": "0.5 ct round, VS2/G", "Size": "Adjustable"},
         tags=["ring", "diamond", "jewellery", "engagement"], bids=[(1, 45000), (4, 47000)]),
    dict(cat="Books, Music & Collectibles", title="Antique Brass Telescope (Victorian)", kind="auction",
         start=12000, inc=500, ends=26 * 60,
         desc="Victorian brass telescope on a mahogany tripod with a leather-bound barrel. A "
              "decorative collector's piece in working order.",
         specs={"Era": "Victorian", "Material": "Brass, mahogany", "Length": "75 cm"},
         tags=["telescope", "antique", "brass", "collectible"]),
    dict(cat="Fashion", title="Limited-Edition Sneakers, UK 9", kind="auction",
         start=8000, inc=500, buy_now=20000, ends=4 * 60,
         desc="Limited-run collaboration sneakers in UK size 9, deadstock with the original box and "
              "tags. Never worn.",
         specs={"Size": "UK 9", "Condition": "Deadstock", "Box": "Original"},
         tags=["sneakers", "limited", "collectible", "shoes"], bids=[(2, 8000), (5, 9500)]),
    dict(cat="Books, Music & Collectibles", title="Acoustic Guitar, Solid Spruce Top", kind="auction",
         start=14000, inc=500, reserve=18000, ends=30 * 60,
         desc="Dreadnought acoustic guitar with a solid spruce top and mahogany back and sides. "
              "Warm, full tone; set up with fresh strings and a gig bag.",
         specs={"Top": "Solid spruce", "Body": "Dreadnought", "Condition": "Excellent"},
         tags=["guitar", "acoustic", "music", "instrument"], bids=[(0, 14000)]),
    dict(cat="Home & Kitchen", title="Handwoven Persian Rug, 6x4 ft", kind="auction",
         start=20000, inc=1000, reserve=30000, ends=48 * 60,
         desc="Handknotted wool rug in rich reds and indigo with a medallion pattern. Dense pile, "
              "natural dyes, and excellent condition.",
         specs={"Size": "6x4 ft", "Material": "Wool", "Origin": "Hand-knotted"},
         tags=["rug", "persian", "handwoven", "decor"], bids=[(3, 20000), (1, 21000), (4, 23000)]),
    dict(cat="Sports & Outdoors", title="Mountain Bike, Hardtail 29er", kind="auction",
         start=15000, inc=500, buy_now=32000, ends=36 * 60,
         desc="Hardtail 29-inch mountain bike with an aluminium frame, 1x11 drivetrain and hydraulic "
              "disc brakes. Lightly ridden and recently serviced.",
         specs={"Frame": "Aluminium", "Wheels": "29 in", "Drivetrain": "1x11", "Brakes": "Hydraulic disc"},
         tags=["bike", "mountain", "cycling", "outdoor"], bids=[(2, 15000)]),
    dict(cat="Furniture", title="Vintage Leather Chesterfield Sofa", kind="auction",
         start=22000, inc=1000, ends=3 * 60,
         desc="Deep-buttoned Chesterfield sofa in oxblood leather with rolled arms. Frame is solid "
              "and the leather has a lovely patina.",
         specs={"Style": "Chesterfield", "Material": "Leather", "Colour": "Oxblood red", "Seats": "3"},
         tags=["sofa", "chesterfield", "leather", "red", "vintage"],
         bids=[(5, 22000), (0, 23500), (4, 25000)]),
    dict(cat="Electronics", title="Refurbished Smartwatch, GPS", kind="auction",
         start=6000, inc=250, ends=5 * 60,
         desc="Certified-refurbished GPS smartwatch with heart-rate and sleep tracking. New strap "
              "and a six-month warranty.",
         specs={"GPS": "Yes", "Battery": "2 days", "Condition": "Refurbished"},
         tags=["smartwatch", "gps", "fitness", "refurbished"], bids=[(1, 6000), (2, 6500)]),
    dict(cat="Home & Kitchen", title="Antique Silver Tea Set, 5 Piece", kind="auction",
         start=9000, inc=500, reserve=12000, ends=40 * 60,
         desc="Five-piece sterling-plated tea set with a teapot, creamer, sugar bowl, tray and "
              "tongs. Hallmarked; hand polished.",
         specs={"Pieces": "5", "Finish": "Silver plate", "Era": "1930s"},
         tags=["tea set", "silver", "antique", "dining"], bids=[(3, 9000)]),
    dict(cat="Books, Music & Collectibles", title="Rare Stamp Collection Album", kind="auction",
         start=3000, inc=200, ends=3 * 24 * 60, starts_in=24 * 60,
         desc="Album of 400+ Indian and Commonwealth stamps from 1940 to 1975, hinged and catalogued. "
              "Opens for bidding tomorrow.",
         specs={"Stamps": "400+", "Period": "1940-1975"}, tags=["stamps", "philately", "collection"]),

    # ------------------------------------------------------------ finished auctions (comparables)
    dict(cat="Watches & Jewellery", title="Vintage Seiko Automatic Watch (1972)", kind="closed",
         final=18500, desc="Vintage Seiko automatic from 1972 with original dial, serviced, steel case.",
         specs={"Year": "1972", "Movement": "Automatic"}, tags=["watch", "vintage", "seiko", "automatic"],
         start=10000, inc=500, ladder=[10000, 12000, 15000, 18500]),
    dict(cat="Watches & Jewellery", title="Vintage Omega De Ville Watch (1971)", kind="closed",
         final=36500, desc="1971 Omega De Ville, automatic, original dial, serviced with receipts.",
         specs={"Year": "1971", "Movement": "Automatic"}, tags=["watch", "vintage", "omega", "automatic"],
         start=24000, inc=500, ladder=[24000, 27000, 31500, 36500]),
    dict(cat="Furniture", title="Leather Chesterfield Sofa, Burgundy", kind="closed", final=31000,
         desc="Burgundy leather Chesterfield, three seats, deep buttoning, excellent condition.",
         specs={"Material": "Leather", "Seats": "3"}, tags=["sofa", "chesterfield", "leather", "red"],
         start=20000, inc=1000, ladder=[20000, 23000, 27000, 31000]),
    dict(cat="Furniture", title="Teak Mid-Century Lounge Chair", kind="closed", final=12500,
         desc="Teak-framed mid-century lounge chair with original cushions.",
         specs={"Material": "Teak", "Style": "Mid-century"}, tags=["armchair", "teak", "mid-century"],
         start=8000, inc=500, ladder=[8000, 9500, 11000, 12500]),
    dict(cat="Electronics", title="Gaming Laptop RTX 4060, Refurbished", kind="closed", final=71000,
         desc="16-inch RTX 4060 gaming laptop, 16 GB RAM, 512 GB SSD, refurbished with warranty.",
         specs={"GPU": "RTX 4060", "RAM": "16 GB"}, tags=["laptop", "gaming", "rtx", "refurbished"],
         start=52000, inc=1000, ladder=[52000, 58000, 65000, 71000]),
    dict(cat="Fashion", title="Limited-Edition Sneakers, UK 8", kind="closed", final=15500,
         desc="Limited collaboration sneakers, deadstock in the box, UK size 8.",
         specs={"Size": "UK 8", "Condition": "Deadstock"}, tags=["sneakers", "limited", "collectible"],
         start=7000, inc=500, ladder=[7000, 10000, 13000, 15500]),
    dict(cat="Sports & Outdoors", title="Hardtail Mountain Bike 29er, Used", kind="closed", final=24500,
         desc="Used hardtail 29-inch mountain bike, aluminium frame, hydraulic brakes, serviced.",
         specs={"Wheels": "29 in", "Frame": "Aluminium"}, tags=["bike", "mountain", "cycling"],
         start=14000, inc=500, ladder=[14000, 17500, 21000, 24500]),
    dict(cat="Home & Kitchen", title="Handwoven Wool Rug, 5x3 ft", kind="closed", final=19500,
         desc="Hand-knotted wool rug, 5x3 ft, floral pattern, natural dyes.",
         specs={"Size": "5x3 ft", "Material": "Wool"}, tags=["rug", "handwoven", "decor"],
         start=12000, inc=500, ladder=[12000, 14500, 17000, 19500]),
    dict(cat="Watches & Jewellery", title="Diamond Solitaire Ring, 0.4 ct", kind="closed", final=52000,
         desc="18k gold solitaire ring with a 0.4 carat round diamond, certified.",
         specs={"Stone": "0.4 ct", "Metal": "18k gold"}, tags=["ring", "diamond", "jewellery"],
         start=34000, inc=1000, ladder=[34000, 41000, 47000, 52000]),
    dict(cat="Books, Music & Collectibles", title="Acoustic Guitar, Solid Cedar Top", kind="closed",
         final=16800, desc="Solid cedar top dreadnought acoustic guitar in excellent condition.",
         specs={"Top": "Solid cedar", "Body": "Dreadnought"}, tags=["guitar", "acoustic", "music"],
         start=12000, inc=400, ladder=[12000, 13600, 15200, 16800]),
]


async def seed_if_empty() -> bool:
    async with db.pool().connection() as conn:
        n = (await (await conn.execute("SELECT count(*) AS n FROM users")).fetchone())["n"]
    if n:
        return False
    await seed()
    return True


# Seconds since the last reset started, per phase. Exposed to admins so a slow or stuck reset on a
# small host can be seen instead of guessed at (GET /api/admin/reseed/status).
PROGRESS: dict[str, float] = {}


def _mark(phase: str, started: float) -> None:
    PROGRESS[phase] = round(time.perf_counter() - started, 2)
    log.info("seed phase %s at %.2fs", phase, PROGRESS[phase])


async def index_products() -> None:
    """Embeddings power semantic search and similar items. Seeding must not fail without them."""
    try:
        from app.ai.indexing import index_all

        async with db.pool().connection() as conn:
            n = await index_all(conn, only_missing=True)
        log.info("indexed %s products for semantic search", n)
    except Exception:  # noqa: BLE001
        log.warning("embedding step skipped (semantic search will use keywords)", exc_info=True)


async def seed(reset: bool = False, index: bool = True) -> None:
    now = datetime.now(UTC)
    started = time.perf_counter()
    PROGRESS.clear()
    # Hash passwords BEFORE touching the database and off the event loop. Argon2 is deliberately
    # slow (a fraction of a CPU on a free host makes it seconds), and doing it inside the
    # transaction held the TRUNCATE locks and froze every other request until it finished.
    def _hash_all() -> tuple[dict[str, str], str]:
        by_email = {email: hash_password(pw) for email, _n, pw, _r in TEST_USERS}
        return by_email, hash_password(secrets.token_urlsafe(16))  # one unusable hash for all ghosts

    user_hashes, ghost_hash = await asyncio.to_thread(_hash_all)
    _mark("hashed_passwords", started)
    async with db.pool().connection() as conn:
        if reset:
            # Fail fast with a clear error if another session holds a lock, instead of hanging.
            await conn.execute("SET LOCAL lock_timeout = '20s'")
            await conn.execute(
                "TRUNCATE users, categories, products, bids, orders, order_items, cart_items, "
                "proxy_bids, product_images RESTART IDENTITY CASCADE")
            _mark("truncated", started)
        cats = {}
        for name in CATEGORIES:
            r = await (await conn.execute(
                "INSERT INTO categories (name) VALUES (%s) RETURNING id", (name,))).fetchone()
            cats[name] = r["id"]
        uid = {}
        for email, name, _pw, role in TEST_USERS:
            r = await (await conn.execute(
                "INSERT INTO users (email, name, password_hash, role) VALUES (%s,%s,%s,%s) RETURNING id",
                (email, name, user_hashes[email], role))).fetchone()
            uid[email] = r["id"]
        seller = uid["admin@market.dev"]
        ghosts = []
        for g in GHOSTS:
            r = await (await conn.execute(
                "INSERT INTO users (email, name, password_hash) VALUES (%s,%s,%s) RETURNING id",
                (f"{g.split()[0].lower()}@ghost.example", g, ghost_hash),
            )).fetchone()
            ghosts.append(r["id"])

        # One round trip reserves every product id; one pipeline then sends all the inserts together.
        # Row by row this was ~450 network round trips, which took over a minute against a remote database.
        product_ids = [r["id"] for r in await (await conn.execute(
            "SELECT nextval(pg_get_serial_sequence('products', 'id')) AS id FROM generate_series(1, %s)",
            (len(CATALOGUE),))).fetchall()]
        _mark("users_and_categories", started)
        async with conn.pipeline():
            for i, it in enumerate(CATALOGUE):
                kind = it.get("kind", "fixed")
                cols = dict(seller_id=seller, category_id=cats[it["cat"]], title=it["title"],
                            description=it["desc"], specs=json.dumps(it["specs"]), tags=it["tags"],
                            created_at=now - timedelta(minutes=len(CATALOGUE) - i))
                if kind == "fixed":
                    cols.update(listing_type="fixed", price=it["price"], stock=it["stock"])
                else:
                    if kind == "closed":
                        start = now - timedelta(days=9 + i % 5)
                        end = now - timedelta(days=2 + i % 5)
                    else:
                        start = now + timedelta(minutes=it["starts_in"]) if "starts_in" in it \
                            else now - timedelta(days=2)
                        end = now + timedelta(minutes=it["ends"])
                    cols.update(
                        listing_type="auction_buy_now" if it.get("buy_now") else "auction", stock=1,
                        starting_price=it["start"], min_increment=it["inc"],
                        reserve_price=it.get("reserve"), buy_now_price=it.get("buy_now"),
                        start_at=start, end_at=end)
                if it.get("featured"):
                    cols["featured"] = True
                pid = cols["id"] = product_ids[i]
                names = list(cols)
                await conn.execute(
                    f"INSERT INTO products ({', '.join(names)}) VALUES ({', '.join(['%s'] * len(names))})",
                    list(cols.values()))
                urls = photo_urls(it["title"]) or [f"/media/placeholder/{pid}/{n}.svg" for n in range(3)]
                for n, url in enumerate(urls):
                    await conn.execute(
                        "INSERT INTO product_images (product_id, url, position) VALUES (%s,%s,%s)", (pid, url, n))

                ladder = [(ghosts[g], amt) for g, amt in it.get("bids", [])]
                if kind == "closed":
                    ladder = [(ghosts[(i + k) % len(ghosts)], amt) for k, amt in enumerate(it["ladder"])]
                for k, (bidder, amt) in enumerate(ladder):
                    await conn.execute(
                        "INSERT INTO bids (product_id, bidder_id, amount, created_at) VALUES (%s,%s,%s,%s)",
                        (pid, bidder, amt, now - timedelta(hours=len(ladder) - k)),
                    )
                if ladder:
                    status = "closed_sold" if kind == "closed" else "active"
                    await conn.execute(
                        "UPDATE products SET current_bid=%s, leader_id=%s, bid_count=%s, status=%s, "
                        "stock=%s WHERE id=%s",
                        (ladder[-1][1], ladder[-1][0], len(ladder), status,
                         0 if kind == "closed" else 1, pid),
                    )
                elif kind == "closed":
                    await conn.execute("UPDATE products SET status='closed_unsold', stock=0 WHERE id=%s", (pid,))
        _mark("inserts_sent", started)
        await conn.commit()
    _mark("committed", started)

    if index:
        await index_products()

    print("\nSeed complete. Log in with:")
    for email, _name, pw, role in TEST_USERS:
        print(f"  {role:5s} {email:20s} password: {pw}")
    print("Auctions ending in 4 / 6 / 8 / 9.5 minutes are ready for a live test.\n")


async def _main() -> None:
    logging.basicConfig(level=logging.INFO)
    await db.open_pool()
    await db.apply_schema()
    try:
        if "--reset" in sys.argv:
            await seed(reset=True)
        elif not await seed_if_empty():
            print("Database already has data. Use --reset to wipe and re-seed.")
    finally:
        await db.close_pool()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(_main())
