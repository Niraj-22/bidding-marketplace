"""Download the product photographs used by the demo catalogue from Wikimedia Commons.

Every photo is an openly licensed Commons file (CC0, public domain, CC BY or CC BY-SA). The picks live in
scripts/photo_picks.json as {slug: [Commons file title, ...]}. This script fetches a resized copy of each into
frontend/public/photos/, and writes the credit data (author, licence, source page) next to them, which the
site shows on its Photo credits page.

    uv run --with pillow python scripts/fetch_photos.py
"""

import io
import json
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "frontend" / "public" / "photos"
PICKS = json.loads((ROOT / "scripts" / "photo_picks.json").read_text(encoding="utf-8"))
UA = "NC-Marketplace-demo/1.0 (portfolio project; github.com/Niraj-22/bidding-marketplace)"
WIDTH = 1100


def api(titles: list[str]) -> dict:
    url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "format": "json", "titles": "|".join(titles), "prop": "imageinfo",
        "iiprop": "url|extmetadata", "iiurlwidth": WIDTH,
        "iiextmetadatafilter": "LicenseShortName|Artist"})
    for i in range(5):
        try:
            out = subprocess.run(["curl", "-s", "-m", "40", "-A", UA, url], capture_output=True, timeout=60).stdout
            return json.loads(out.decode("utf-8"))
        except Exception:
            time.sleep(2 + i)
    raise SystemExit("could not reach the Wikimedia API")


def download(url: str) -> bytes:
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60) as r:
                return r.read()
        except Exception:
            time.sleep(2 + i)
    raise SystemExit(f"could not download {url}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    titles = sorted({t for lst in PICKS.values() for t in lst})
    meta: dict[str, dict] = {}
    for i in range(0, len(titles), 25):
        data = api(titles[i:i + 25])
        norm = {n["to"]: n["from"] for n in data.get("query", {}).get("normalized", [])}
        for p in data.get("query", {}).get("pages", {}).values():
            ii = (p.get("imageinfo") or [None])[0]
            if ii:
                meta[norm.get(p["title"], p["title"])] = meta[p["title"]] = {
                    "thumb": ii["thumburl"], "page": ii["descriptionurl"],
                    "license": ii["extmetadata"].get("LicenseShortName", {}).get("value", ""),
                    "author": re.sub(r"<[^>]+>", "", ii["extmetadata"].get("Artist", {}).get("value", "")).strip() or "Unknown",
                    "title": p["title"].removeprefix("File:").rsplit(".", 1)[0]}
    credits, manifest = [], {}
    for slug, files in PICKS.items():
        got = 0
        for title in files:
            m = meta.get(title) or meta.get(title.replace("_", " "))
            if not m:
                print("MISSING", slug, title)
                continue
            img = Image.open(io.BytesIO(download(m["thumb"]))).convert("RGB")
            img.thumbnail((WIDTH, WIDTH * 2))
            name = f"{slug}-{got}.jpg"
            img.save(OUT / name, "JPEG", quality=80, optimize=True, progressive=True)
            credits.append({"file": name, **{k: m[k] for k in ("title", "author", "license", "page")}})
            got += 1
        manifest[slug] = got
        print(f"{slug}: {got} photo(s)")
    (OUT / "credits.json").write_text(json.dumps(credits, indent=1, ensure_ascii=False), encoding="utf-8")
    (ROOT / "backend" / "app" / "photo_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{len(credits)} photos, {sum(p.stat().st_size for p in OUT.glob('*.jpg')) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
