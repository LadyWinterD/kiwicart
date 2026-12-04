"""
Local price database: one product list per supermarket group, one price row per store.

    catalog_products  one row per product per source ('foodstuffs' = PAK'nSAVE + New World,
                      'woolworths'); name, size, category, barcode, local image path
    store_prices      one row per (store, product): that store's own real price, in cents
    price_changes     a row only when a store's price or deal changed (history)
    scrape_runs       every crawl: store, kind, when, how many, ok / error

Crawls
    specials  every day     only products on promotion (about 1 minute a store)
    full      twice a week  every product (about 3-4 minutes a store)

Images: one 240px WebP per catalog product, shared by every branch
(backend/data/images/<source>/<id>.webp, served at /product-images/...).

The chains' website APIs are unofficial; requests are paced (one page at a
time per store, 0.08-0.2 s apart, a few stores per chain at once). If a site answers
429 or 403, the Throttle for that chain waits and slows right down.
"""
from __future__ import annotations

import asyncio
import io
import json
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from database import get_db
from services.live_prices import FOODSTUFFS, UA, WW_SITE, chain_of

DATA = Path(__file__).resolve().parent.parent / "data"
IMAGE_DIR = DATA / "images"

SCHEMA = """
CREATE TABLE IF NOT EXISTS catalog_products (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    source         TEXT NOT NULL,          -- 'foodstuffs' | 'woolworths'
    ext_id         TEXT NOT NULL,          -- chain product id / sku
    name           TEXT NOT NULL,
    brand          TEXT,
    size_text      TEXT,                   -- as the shop writes it: '500g', 'kg', '6pk'
    unit_qty       REAL,                   -- 500 (with unit 'g'), 1 (with 'ea')
    unit           TEXT,                   -- 'g' | 'ml' | 'ea'
    sold_by_weight INTEGER DEFAULT 0,
    category       TEXT,
    subcategory    TEXT,
    barcode        TEXT,
    image_path     TEXT,                   -- '/product-images/foodstuffs/5046503.webp'
    image_src      TEXT,                   -- where the picture comes from (downloaded once)
    first_seen     TEXT,
    last_seen      TEXT,
    UNIQUE (source, ext_id)
);

CREATE TABLE IF NOT EXISTS store_prices (
    store_id          INTEGER NOT NULL,
    product_id        INTEGER NOT NULL,
    price_cents       INTEGER NOT NULL,    -- what one item costs today (non-member)
    was_cents         INTEGER,             -- normal price, when known
    unit_price_cents  INTEGER,             -- per unit_basis
    unit_basis        TEXT,                -- 'kg' | 'L' | 'ea'
    promo_type        TEXT,                -- NULL | 'price' | 'multibuy' | 'club'
    promo_qty         INTEGER,             -- 3 (for '3 for $5')
    promo_total_cents INTEGER,             -- 500 (for '3 for $5'), or the club price
    club_only         INTEGER DEFAULT 0,
    promo_ends        TEXT,
    scraped_at        TEXT NOT NULL,
    PRIMARY KEY (store_id, product_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_store_prices_product ON store_prices(product_id);
CREATE INDEX IF NOT EXISTS idx_store_prices_promo   ON store_prices(store_id, promo_type);

CREATE TABLE IF NOT EXISTS price_changes (
    store_id     INTEGER NOT NULL,
    product_id   INTEGER NOT NULL,
    price_cents  INTEGER,
    promo_type   TEXT,
    promo_total_cents INTEGER,
    changed_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_price_changes ON price_changes(product_id, store_id, changed_at);

CREATE TABLE IF NOT EXISTS scrape_runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id    INTEGER,
    kind        TEXT NOT NULL,             -- 'specials' | 'full'
    started_at  TEXT NOT NULL,
    finished_at TEXT,
    items       INTEGER DEFAULT 0,
    images_new  INTEGER DEFAULT 0,
    status      TEXT,                      -- 'running' | 'ok' | 'error'
    error       TEXT
);
"""

PROMO_CATEGORIES = {"featured", "christmas", "easter", "pams"}
_lock = asyncio.Lock()  # one crawl at a time


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _cents(dollars: Any) -> int | None:
    try:
        return int(round(float(dollars) * 100)) if dollars is not None else None
    except (TypeError, ValueError):
        return None


class Throttle:
    """How long to wait between pages, per chain. Short while the site is happy; when it says
    'too many' (429) or 'no' (403), wait much longer and slowly speed up again."""

    BASE = (0.08, 0.2)  # seconds between pages (pages themselves take 0.1-1.6 s)

    def __init__(self) -> None:
        self.factor = 1.0
        self.ok = 0

    async def pause(self) -> None:
        lo, hi = self.BASE
        await asyncio.sleep(random.uniform(lo, hi) * self.factor)

    def good(self) -> None:
        self.ok += 1
        if self.factor > 1 and self.ok >= 100:  # 100 good pages: a bit faster again
            self.factor, self.ok = max(1.0, self.factor / 2), 0

    async def pushed_back(self, status: int) -> None:
        self.factor, self.ok = min(self.factor * 3, 30.0), 0
        print(f"[prices] site said {status}: slowing down (x{self.factor:.0f})", flush=True)
        await asyncio.sleep(20 * min(self.factor, 6))


THROTTLE: dict[str, Throttle] = {}


def throttle(group: str) -> Throttle:
    return THROTTLE.setdefault(group, Throttle())


async def _pause() -> None:
    await asyncio.sleep(random.uniform(0.3, 0.8))


async def init_price_db(db) -> None:
    await db.executescript(SCHEMA)
    await db.commit()
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)


# ── size & unit price helpers ────────────────────────────────────────────────

_SIZE = re.compile(r"([\d.]+)\s*(kg|g|ml|l|pk|pack|ea)\b", re.I)


def parse_size(text: str | None) -> tuple[float | None, str | None]:
    """'500g' -> (500,'g'); '1.5kg' -> (1500,'g'); '2L' -> (2000,'ml'); '6pk' -> (6,'ea')."""
    if not text:
        return None, None
    m = _SIZE.search(text)
    if not m:
        return (1, "ea") if text.strip().lower() in ("ea", "each", "1pk") else (None, None)
    n, u = float(m.group(1)), m.group(2).lower()
    if u == "kg":
        return n * 1000, "g"
    if u == "l":
        return n * 1000, "ml"
    if u in ("pk", "pack", "ea"):
        return n, "ea"
    return n, u


def per_basis(price_cents: float | None, qty: float | None, uom: str | None) -> tuple[int | None, str | None]:
    """Unit price normalised to per kg / per L / per each."""
    if price_cents is None or not qty or not uom:
        return None, None
    u = uom.strip().lower()
    if u == "kg":
        return round(price_cents / qty), "kg"
    if u == "g":
        return round(price_cents * 1000 / qty), "kg"
    if u == "l":
        return round(price_cents / qty), "L"
    if u == "ml":
        return round(price_cents * 1000 / qty), "L"
    if u in ("ea", "each", "pk"):
        return round(price_cents / qty), "ea"
    return None, None


# ── Foodstuffs (PAK'nSAVE, New World) ────────────────────────────────────────

def _fs_category(p: dict) -> tuple[str | None, str | None]:
    for t in p.get("categoryTrees") or []:
        l0 = (t.get("level0") or "").strip()
        if l0 and not l0.startswith("$") and l0.lower() not in PROMO_CATEGORIES:
            return l0, t.get("level1")
    t = (p.get("categoryTrees") or [{}])[0]
    return t.get("level0"), t.get("level1")


def fs_normalise(p: dict) -> dict | None:
    single = p.get("singlePrice") or {}
    base = single.get("price")
    if not base:
        return None
    promos = p.get("promotions") or []
    best = next((x for x in promos if x.get("bestPromotion")), promos[0] if promos else None)
    price, comp = base, single.get("comparativePrice")
    promo_type = promo_qty = promo_total = None
    club = False
    if best and best.get("rewardValue"):
        thr = max(1, int(best.get("threshold") or 1))
        reward = int(best["rewardValue"])
        club = bool(best.get("cardDependencyFlag"))
        if thr > 1:
            promo_type, promo_qty, promo_total = "multibuy", thr, reward
        elif club:
            promo_type, promo_qty, promo_total = "club", 1, reward
        else:
            promo_type = "price"
            price = min(base, reward)
            comp = best.get("comparativePrice") or comp
    unit_cents = basis = None
    if comp:
        unit_cents, basis = per_basis(comp.get("pricePerUnit"), comp.get("unitQuantity"), comp.get("unitQuantityUom"))
    cat, sub = _fs_category(p)
    size = p.get("displayName") or ""
    qty, unit = parse_size(size)
    pid = str(p.get("productId") or "")
    img_id = pid.split("-")[0]
    return {
        "ext_id": pid, "name": p.get("name") or "", "brand": p.get("brand"),
        "size_text": size, "unit_qty": qty, "unit": unit,
        "sold_by_weight": int(p.get("saleType") == "WEIGHT" or size.strip().lower() == "kg"),
        "category": cat, "subcategory": sub, "barcode": None,
        "image_src": f"https://a.fsimg.co.nz/product/retail/fan/image/400x400/{img_id}.png" if img_id else None,
        "image_key": img_id,
        "price_cents": int(price), "was_cents": None,
        "unit_price_cents": unit_cents, "unit_basis": basis,
        "promo_type": promo_type, "promo_qty": promo_qty, "promo_total_cents": promo_total,
        "club_only": int(club), "promo_ends": None,
    }


class FoodstuffsCrawler:
    def __init__(self, client: httpx.AsyncClient, chain: str, store_ext_id: str):
        self.c = client
        self.site, self.api = FOODSTUFFS[chain]
        self.sid = store_ext_id
        self.h: dict[str, str] = {}

    async def login(self) -> None:
        r = await self.c.post(self.site + "/api/user/get-current-user",
                              headers={"Content-Type": "application/json"}, content="{}")
        r.raise_for_status()
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}", "Content-Type": "application/json"}

    async def _page(self, filters: str, page: int, facets: list[str]) -> dict:
        body = {
            "algoliaQuery": {"attributesToHighlight": [], "attributesToRetrieve": ["productID"],
                             "facets": facets, "filters": filters, "hitsPerPage": 50, "page": page,
                             "query": "", "analyticsTags": ["fs#WEB:desktop"]},
            "algoliaFacetQueries": [], "storeId": self.sid, "hitsPerPage": 50, "page": page,
            "sortOrder": "NI_POPULARITY_ASC", "tobaccoQuery": False,
            "precisionMedia": {"adDomain": "CATEGORY_PAGE", "adPositions": [],
                               "publishImpressionEvent": False, "disableAds": True},
        }
        t = throttle("foodstuffs")  # PAK'nSAVE and New World share one website API
        for attempt in range(4):
            r = await self.c.post(self.api + "/v1/edge/search/paginated/products", headers=self.h, json=body)
            if r.status_code == 401 and attempt == 0:
                await self.login()  # guest token expired
                continue
            if r.status_code in (403, 429) and attempt < 3:
                await t.pushed_back(r.status_code)
                continue
            if r.status_code in (500, 502, 503) and attempt < 3:
                await asyncio.sleep(3 * (attempt + 1))
                continue
            r.raise_for_status()
            t.good()
            return r.json()
        return {}

    async def _all_pages(self, filters: str, seen: dict[str, dict]) -> None:
        page = 0
        while True:
            d = await self._page(filters, page, [])
            for p in d.get("products") or []:
                n = fs_normalise(p)
                if n:
                    seen.setdefault(n["ext_id"], n)
            page += 1
            if page >= (d.get("totalPages") or 0) or not d.get("products"):
                break
            await throttle("foodstuffs").pause()

    async def crawl(self, specials_only: bool) -> list[dict]:
        """Every product (or every promo) at this store. Split by category: one query returns at most 1000."""
        await self.login()
        base = f"stores:{self.sid}" + (f" AND onPromotion:{self.sid}" if specials_only else "")
        first = await self._page(base, 0, ["category0NI"])
        cats = ((first.get("algoliaSearchResult") or {}).get("facets") or {}).get("category0NI") or {}
        seen: dict[str, dict] = {}
        t = throttle("foodstuffs")
        for cat, count in sorted(cats.items(), key=lambda x: -x[1]):
            await t.pause()
            esc = cat.replace('"', '\\"')
            f0 = f'{base} AND category0NI:"{esc}"'
            if count <= 1000:
                await self._all_pages(f0, seen)
                continue
            sub = await self._page(f0, 0, ["category1NI"])
            subs = ((sub.get("algoliaSearchResult") or {}).get("facets") or {}).get("category1NI") or {}
            for s in subs:
                await t.pause()
                await self._all_pages(f'{f0} AND category1NI:"{s.replace(chr(34), chr(92) + chr(34))}"', seen)
        return list(seen.values())


# ── Woolworths ───────────────────────────────────────────────────────────────

def _ww_unit(size: dict) -> tuple[int | None, str | None]:
    cup, measure = size.get("cupPrice"), size.get("cupMeasure")
    if cup is None or not measure:
        return None, None
    m = re.match(r"\s*([\d.]+)\s*([a-zA-Z]+)", measure)
    if not m:
        return None, None
    return per_basis(cup * 100, float(m.group(1)), m.group(2))


def ww_normalise(p: dict) -> dict | None:
    if p.get("type") != "Product":
        return None
    pr = p.get("price") or {}
    sale, orig = _cents(pr.get("salePrice")), _cents(pr.get("originalPrice"))
    if not sale:
        return None
    orig = orig or sale
    multi = (p.get("productTag") or {}).get("multiBuy") or {}
    promo_type = promo_qty = promo_total = None
    was = None
    club = bool(pr.get("isClubPrice"))
    price = sale
    if club:
        # salePrice is the Everyday Rewards price; everyone else pays originalPrice
        price, promo_type, promo_qty, promo_total = orig, "club", 1, sale
    elif multi.get("quantity") and multi.get("value"):
        promo_type, promo_qty, promo_total = "multibuy", int(multi["quantity"]), _cents(multi["value"])
    elif pr.get("isSpecial"):
        promo_type = "price"
        was = orig if orig > sale else None
    size = p.get("size") or {}
    unit_cents, basis = _ww_unit(size)
    size_text = size.get("volumeSize") or p.get("unit") or ""
    qty, unit = parse_size(size_text)
    dept = (p.get("departments") or [{}])[0].get("name")
    name = " ".join(w.capitalize() for w in (p.get("name") or "").split())
    img = (p.get("images") or {}).get("big") or (p.get("images") or {}).get("small")
    if img:
        img = re.sub(r"w=\d+&h=\d+", "w=400&h=400", img)
    sku = str(p.get("sku") or "")
    return {
        "ext_id": sku, "name": name, "brand": (p.get("brand") or "").title() or None,
        "size_text": size_text, "unit_qty": qty, "unit": unit,
        "sold_by_weight": int((p.get("unit") or "").lower() == "kg"),
        "category": dept, "subcategory": None, "barcode": p.get("barcode"),
        "image_src": img, "image_key": sku,
        "price_cents": price, "was_cents": was,
        "unit_price_cents": unit_cents, "unit_basis": basis,
        "promo_type": promo_type, "promo_qty": promo_qty, "promo_total_cents": promo_total,
        "club_only": int(club), "promo_ends": pr.get("promotionEndDate"),
    }


class WoolworthsCrawler:
    H = {"x-requested-with": "OnlineShopping.WebApp", "Accept": "application/json"}

    def __init__(self, client: httpx.AsyncClient, address_id: str):
        self.c = client
        self.address_id = int(address_id)
        self.departments: list[str] = []

    async def login(self) -> None:
        await self.c.get(WW_SITE + "/")
        r = await self.c.put(WW_SITE + "/api/v1/fulfilment/my/pickup-addresses",
                             headers=self.H, json={"addressId": self.address_id})
        r.raise_for_status()
        d = r.json()
        if not d.get("isSuccessful", True):
            raise RuntimeError(f"Woolworths would not select store {self.address_id}")
        self.departments = [b["url"] for b in d.get("browse") or [] if b.get("url")]

    async def _pages(self, params: dict, seen: dict[str, dict]) -> None:
        page = 1
        while page <= 200:
            t = throttle("woolworths")
            for attempt in range(4):
                r = await self.c.get(WW_SITE + "/api/v1/products", headers=self.H,
                                     params={**params, "size": "120", "page": str(page),
                                             "inStockProductsOnly": "false"})
                if r.status_code in (403, 429) and attempt < 3:
                    await t.pushed_back(r.status_code)
                    continue
                if r.status_code in (500, 502, 503) and attempt < 3:
                    await asyncio.sleep(3 * (attempt + 1))
                    continue
                r.raise_for_status()
                t.good()
                break
            items = (r.json().get("products") or {}).get("items") or []
            if not items:
                break
            for it in items:
                n = ww_normalise(it)
                if n:
                    seen.setdefault(n["ext_id"], n)
            page += 1
            await t.pause()

    async def crawl(self, specials_only: bool) -> list[dict]:
        await self.login()
        seen: dict[str, dict] = {}
        if specials_only:
            await self._pages({"target": "specials"}, seen)
        else:
            for dept in self.departments:
                await self._pages({"target": "browse", "dasFilter": f"Department;;{dept};false"}, seen)
        return list(seen.values())


# ── saving ───────────────────────────────────────────────────────────────────

def _source(chain: str) -> str:
    return "woolworths" if chain == "woolworths" else "foodstuffs"


async def _save(db, store_id: int, source: str, items: list[dict], specials_only: bool) -> dict:
    now = _now()
    # 1. products (shared by every store of this source)
    await db.executemany(
        """INSERT INTO catalog_products
             (source, ext_id, name, brand, size_text, unit_qty, unit, sold_by_weight,
              category, subcategory, barcode, image_src, first_seen, last_seen)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(source, ext_id) DO UPDATE SET
             name=excluded.name, brand=COALESCE(excluded.brand, brand),
             size_text=excluded.size_text, unit_qty=excluded.unit_qty, unit=excluded.unit,
             sold_by_weight=excluded.sold_by_weight, category=COALESCE(excluded.category, category),
             subcategory=COALESCE(excluded.subcategory, subcategory),
             barcode=COALESCE(excluded.barcode, barcode),
             image_src=COALESCE(image_src, excluded.image_src), last_seen=excluded.last_seen""",
        [(source, i["ext_id"], i["name"], i["brand"], i["size_text"], i["unit_qty"], i["unit"],
          i["sold_by_weight"], i["category"], i["subcategory"], i["barcode"], i["image_src"], now, now)
         for i in items],
    )
    async with db.execute("SELECT ext_id, id FROM catalog_products WHERE source = ?", (source,)) as cur:
        ids = {r[0]: r[1] for r in await cur.fetchall()}

    # 2. this store's prices
    async with db.execute(
        """SELECT product_id, price_cents, was_cents, promo_type, promo_total_cents
           FROM store_prices WHERE store_id = ?""", (store_id,)) as cur:
        old = {r[0]: tuple(r[1:]) for r in await cur.fetchall()}

    rows, changes, seen = [], [], set()
    for i in items:
        pid = ids.get(i["ext_id"])
        if pid is None:
            continue
        seen.add(pid)
        prev = old.get(pid)
        was = i["was_cents"]
        if was is None and i["promo_type"] == "price" and prev:
            # Foodstuffs hides the normal price: use the last normal price we saw
            p_price, p_was, p_type, _ = prev
            was = p_was if p_type else (p_price if p_price and p_price > i["price_cents"] else None)
        rows.append((store_id, pid, i["price_cents"], was, i["unit_price_cents"], i["unit_basis"],
                     i["promo_type"], i["promo_qty"], i["promo_total_cents"], i["club_only"],
                     i["promo_ends"], now))
        # history: only real changes (a store's first crawl is the starting point, not a change)
        if old and (not prev or prev[0] != i["price_cents"] or prev[2] != i["promo_type"]
                    or prev[3] != i["promo_total_cents"]):
            changes.append((store_id, pid, i["price_cents"], i["promo_type"], i["promo_total_cents"], now))

    await db.executemany(
        """INSERT INTO store_prices
             (store_id, product_id, price_cents, was_cents, unit_price_cents, unit_basis,
              promo_type, promo_qty, promo_total_cents, club_only, promo_ends, scraped_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(store_id, product_id) DO UPDATE SET
             price_cents=excluded.price_cents, was_cents=excluded.was_cents,
             unit_price_cents=excluded.unit_price_cents, unit_basis=excluded.unit_basis,
             promo_type=excluded.promo_type, promo_qty=excluded.promo_qty,
             promo_total_cents=excluded.promo_total_cents, club_only=excluded.club_only,
             promo_ends=excluded.promo_ends, scraped_at=excluded.scraped_at""",
        rows,
    )
    await db.executemany("INSERT INTO price_changes VALUES (?,?,?,?,?,?)", changes)

    # 3. what was not in this crawl
    ended = removed = 0
    gone = [pid for pid in old if pid not in seen]
    if specials_only:
        # deals that are over: back to the normal price if we know it, else drop the row
        for pid in gone:
            p_price, p_was, p_type, _ = old[pid]
            if not p_type:
                continue
            if p_was:
                await db.execute(
                    """UPDATE store_prices SET price_cents=?, was_cents=NULL, promo_type=NULL, promo_qty=NULL,
                              promo_total_cents=NULL, club_only=0, promo_ends=NULL WHERE store_id=? AND product_id=?""",
                    (p_was, store_id, pid))
            else:
                await db.execute("DELETE FROM store_prices WHERE store_id=? AND product_id=?", (store_id, pid))
            ended += 1
    elif len(seen) >= 0.5 * len(old):
        # full crawl looks complete: products no longer sold here are removed
        for pid in gone:
            await db.execute("DELETE FROM store_prices WHERE store_id=? AND product_id=?", (store_id, pid))
            removed += 1
    await db.commit()
    return {"items": len(rows), "changed": len(changes), "deals_ended": ended, "removed": removed}


# ── images (one per product, shared by all branches) ─────────────────────────

async def download_images(db, limit: int = 20000) -> int:
    from PIL import Image

    async with db.execute(
        """SELECT id, source, ext_id, image_src FROM catalog_products
           WHERE image_path IS NULL AND image_src IS NOT NULL LIMIT ?""", (limit,)) as cur:
        todo = [tuple(r) for r in await cur.fetchall()]
    if not todo:
        return 0
    gate = asyncio.Semaphore(6)
    done: list[tuple[str, int]] = []

    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers={"User-Agent": UA}) as c:
        async def one(pid: int, source: str, ext: str, src: str):
            key = re.sub(r"[^A-Za-z0-9_-]", "_", ext.split("-")[0] if source == "foodstuffs" else ext)
            path = IMAGE_DIR / source / f"{key}.webp"
            rel = f"/product-images/{source}/{key}.webp"
            if path.exists():  # PAK'nSAVE and New World share Foodstuffs pictures
                done.append((rel, pid))
                return
            async with gate:
                try:
                    r = await c.get(src)
                    r.raise_for_status()
                    im = Image.open(io.BytesIO(r.content)).convert("RGBA")
                    bg = Image.new("RGB", im.size, "white")
                    bg.paste(im, mask=im.split()[3])
                    bg.thumbnail((240, 240))
                    path.parent.mkdir(parents=True, exist_ok=True)
                    bg.save(path, "WEBP", quality=80, method=4)
                    done.append((rel, pid))
                except Exception as e:
                    print(f"[images] {source}:{ext} failed: {e}")
                await asyncio.sleep(random.uniform(0.05, 0.2))

        await asyncio.gather(*(one(*t) for t in todo))

    await db.executemany("UPDATE catalog_products SET image_path=? WHERE id=?", done)
    await db.commit()
    return len(done)


# ── runs ─────────────────────────────────────────────────────────────────────

async def crawl_store(store: dict, kind: str) -> dict:
    chain = chain_of(store["name"])
    if not chain or not store.get("ext_id"):
        return {"store": store["name"], "status": "skipped", "error": "no chain store id"}
    db = await get_db()
    started = time.time()
    cur = await db.execute(
        "INSERT INTO scrape_runs (store_id, kind, started_at, status) VALUES (?,?,?, 'running')",
        (store["id"], kind, _now()))
    run_id = cur.lastrowid
    await db.commit()
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers={"User-Agent": UA}) as c:
            crawler = (WoolworthsCrawler(c, store["ext_id"]) if chain == "woolworths"
                       else FoodstuffsCrawler(c, chain, store["ext_id"]))
            items = await crawler.crawl(specials_only=(kind == "specials"))
        if not items:
            raise RuntimeError("the shop returned no products")
        saved = await _save(db, store["id"], _source(chain), items, kind == "specials")
        await db.execute("UPDATE scrape_runs SET finished_at=?, items=?, status='ok' WHERE id=?",
                         (_now(), saved["items"], run_id))
        await db.commit()
        return {"store": store.get("store_name") or store["name"], "kind": kind, "status": "ok",
                "seconds": round(time.time() - started, 1), **saved}
    except Exception as e:
        await db.execute("UPDATE scrape_runs SET finished_at=?, status='error', error=? WHERE id=?",
                         (_now(), str(e)[:500], run_id))
        await db.commit()
        return {"store": store["name"], "kind": kind, "status": "error", "error": str(e)[:200],
                "seconds": round(time.time() - started, 1)}
    finally:
        await db.close()


async def forget_store(db, store_id: int) -> None:
    """The household switched this slot to another branch: its old prices and crawl history no longer apply."""
    await db.execute("DELETE FROM store_prices WHERE store_id = ?", (store_id,))
    await db.execute("DELETE FROM price_changes WHERE store_id = ?", (store_id,))
    await db.execute("DELETE FROM scrape_runs WHERE store_id = ?", (store_id,))


async def add_region(db, region: str) -> list[int]:
    """Put every store of a region in `stores` (not shown on pages: active=0) so it is crawled.
    Returns the ids of stores added now."""
    from services.store_locator import CHAIN_LABEL, region_stores

    found = await region_stores(region)
    async with db.execute("SELECT id, ext_id FROM stores") as cur:
        have = {r[1]: r[0] for r in await cur.fetchall() if r[1]}
    added = []
    for s in found:
        if s["ext_id"] in have:
            # keep a narrower region it already has ('wellington' stays 'wellington')
            await db.execute("UPDATE stores SET region=COALESCE(region, ?) WHERE id=?", (region, have[s["ext_id"]]))
            continue
        cur = await db.execute(
            """INSERT INTO stores (name, suburb, city, lat, lng, ext_id, store_name, address, active, region)
               VALUES (?,?,?,?,?,?,?,?,0,?)""",
            (CHAIN_LABEL[s["chain"]], s["suburb"], s.get("area") or "", s["lat"], s["lng"], s["ext_id"],
             s["name"], s["address"], region),
        )
        added.append(cur.lastrowid)
    await db.commit()
    return added


# Stores crawled at the same time per chain. Woolworths pages are slow (1.6 s), so more at once.
# PAK'nSAVE + New World together make 4 visitors on the Foodstuffs API, paced by one Throttle.
PARALLEL = {"woolworths": 3, "paknsave": 2, "newworld": 2}


async def _crawl_one_chain(stores: list[dict], kind: str) -> list[dict]:
    """A few stores at a time per chain (PARALLEL); the shared Throttle slows them if the site complains."""
    if not stores:
        return []
    gate = asyncio.Semaphore(PARALLEL.get(chain_of(stores[0]["name"]) or "", 1))

    async def one(s: dict) -> dict:
        async with gate:
            return await crawl_store(s, kind)

    return list(await asyncio.gather(*(one(s) for s in stores)))


async def run(kind: str = "specials", with_images: bool = True, store_ids: list[int] | None = None) -> dict:
    """Crawl every store (or just store_ids): the three chains side by side, then fetch new pictures."""
    if kind not in ("specials", "full"):
        raise ValueError("kind must be 'specials' or 'full'")
    async with _lock:
        db = await get_db()
        try:
            await init_price_db(db)
            async with db.execute("SELECT id, name, suburb, ext_id, store_name FROM stores ORDER BY id") as cur:
                stores = [dict(r) for r in await cur.fetchall()]
            if store_ids is not None:
                stores = [s for s in stores if s["id"] in store_ids]
        finally:
            await db.close()
        t = time.time()
        by_chain: dict[str, list[dict]] = {}
        for s in sorted(stores, key=lambda s: s["id"]):  # the household's stores (low ids) first
            by_chain.setdefault(chain_of(s["name"]) or "?", []).append(s)
        results = [r for chain in await asyncio.gather(*(_crawl_one_chain(v, kind) for v in by_chain.values()))
                   for r in chain]
        db = await get_db()
        try:  # new products from this crawl get their home-page category
            from services.categories import assign_home_categories
            await assign_home_categories(db, only_missing=True)
        finally:
            await db.close()
        images = 0
        if with_images:
            db = await get_db()
            try:
                images = await download_images(db)
            finally:
                await db.close()
        return {"kind": kind, "stores": results, "images_new": images, "seconds": round(time.time() - t, 1)}


async def mark_interrupted(db) -> None:
    """At start-up: a crawl still 'running' was cut off when the server stopped.
    It is forgotten (not an error), so that store is simply crawled again soon."""
    await db.execute("DELETE FROM scrape_runs WHERE status='running'")
    await db.commit()


async def last_ok(kind: str) -> str | None:
    db = await get_db()
    try:
        await init_price_db(db)
        async with db.execute(
            """SELECT MIN(last) FROM (SELECT store_id, MAX(finished_at) AS last FROM scrape_runs
               WHERE kind = ? AND status = 'ok' GROUP BY store_id)""", (kind,)) as cur:
            row = await cur.fetchone()
        async with db.execute("SELECT COUNT(*) FROM stores") as cur:
            n_stores = (await cur.fetchone())[0]
        async with db.execute(
            "SELECT COUNT(DISTINCT store_id) FROM scrape_runs WHERE kind=? AND status='ok'", (kind,)) as cur:
            n_ok = (await cur.fetchone())[0]
        return row[0] if row and n_ok >= n_stores else None
    finally:
        await db.close()


async def due_stores(kind: str, max_age_h: float, retry_h: float = 3) -> list[int]:
    """Stores whose `kind` crawl is due: never done, last success older than max_age_h,
    or last try failed more than retry_h ago. (A full crawl also counts as fresh specials.)"""
    kinds = ("full",) if kind == "full" else ("full", "specials")
    marks = ",".join("?" * len(kinds))
    db = await get_db()
    try:
        await init_price_db(db)
        async with db.execute("SELECT id FROM stores") as cur:
            ids = [r[0] for r in await cur.fetchall()]
        async with db.execute(
            f"""SELECT store_id, MAX(CASE WHEN status='ok' THEN finished_at END),
                       MAX(CASE WHEN status='error' THEN finished_at END)
                FROM scrape_runs WHERE kind IN ({marks}) GROUP BY store_id""", kinds) as cur:
            runs = {r[0]: (r[1], r[2]) for r in await cur.fetchall()}
    finally:
        await db.close()
    now = datetime.now(timezone.utc)

    def hours(ts: str | None) -> float:
        return (now - datetime.fromisoformat(ts)).total_seconds() / 3600 if ts else 1e9

    due = []
    for sid in ids:
        ok, err = runs.get(sid, (None, None))
        if hours(ok) < max_age_h:
            continue
        if err and (not ok or err > ok) and hours(err) < retry_h:
            continue  # failed a moment ago: wait before trying again
        due.append(sid)
    return due


PER_CHAIN_BATCH = 9  # stores per chain in one round (~10-15 min), so nothing waits hours behind a long crawl


async def _next_batch() -> tuple[str, list[int], bool] | None:
    """What to crawl next. Order: the stores households use (full, then specials), then every
    other store (full first, so a new store gets all its products), then their specials."""
    from services.areas import used_store_ids
    db = await get_db()
    try:
        async with db.execute("SELECT id, name FROM stores") as cur:
            rows = [tuple(r) for r in await cur.fetchall()]
        active = await used_store_ids(db)  # stores some household shops at
    finally:
        await db.close()
    chain = {r[0]: chain_of(r[1]) or "?" for r in rows}
    full_due = await due_stores("full", 84)
    spec_due = [s for s in await due_stores("specials", 20) if s not in full_due]
    for kind, ids in (("full", [s for s in full_due if s in active]),
                      ("specials", [s for s in spec_due if s in active]),
                      ("full", [s for s in full_due if s not in active]),
                      ("specials", [s for s in spec_due if s not in active])):
        if not ids:
            continue
        batch, per = [], {}
        for s in sorted(ids):
            if per.get(chain[s], 0) < PER_CHAIN_BATCH:
                per[chain[s]] = per.get(chain[s], 0) + 1
                batch.append(s)
        return kind, batch, any(s in active for s in batch)
    return None


async def scheduler(stop: asyncio.Event) -> None:
    """Specials once a day; every product twice a week (3.5 days); only stores that are due,
    a few at a time; straight on to the next batch while there is more to do."""
    while not stop.is_set():
        busy = False
        try:
            nxt = await _next_batch()
            if nxt:
                kind, ids, has_active = nxt
                busy = True
                print(f"[prices] {kind} crawl starting for {len(ids)} stores", flush=True)
                res = await run(kind, store_ids=ids)
                print(f"[prices] {kind} done in {res['seconds']}s: "
                      + ", ".join(f"{s['store']} {s['status']} {s.get('items', '')}" for s in res["stores"])
                      + f", {res['images_new']} new images", flush=True)
                if has_active:
                    # recipe library costs follow each area's stores' prices
                    try:
                        from services import recipe_library, tenant
                        db = await get_db()
                        try:
                            async with db.execute(
                                    "SELECT DISTINCT store_ids FROM household WHERE store_ids IS NOT NULL") as cur:
                                sets = {tuple(json.loads(r[0])) for r in await cur.fetchall()}
                        finally:
                            await db.close()
                        sets.add(tenant.DEFAULT_STORES)
                        for ids in sets:
                            await recipe_library.reprice_for(ids)
                    except Exception as e:
                        print(f"[prices] recipe repricing failed: {e}")
            # pictures still missing (e.g. the server restarted mid-download)
            db = await get_db()
            try:
                n = await download_images(db, limit=3000)
                if n:
                    print(f"[prices] {n} more product images saved")
            finally:
                await db.close()
        except Exception as e:
            print(f"[prices] scheduler error: {e}")
        try:
            # more to do: go on after a short pause; else look again in 30 minutes
            await asyncio.wait_for(stop.wait(), timeout=5 if busy else 1800)
        except asyncio.TimeoutError:
            pass


if __name__ == "__main__":  # python -m services.price_db specials|full
    import sys
    print(json.dumps(asyncio.run(run(sys.argv[1] if len(sys.argv) > 1 else "specials")), indent=1))
