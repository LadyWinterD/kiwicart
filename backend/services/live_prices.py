"""
Live NZ supermarket prices.

Talks to the same JSON APIs the chains' own websites use:
- Woolworths NZ   : www.woolworths.co.nz/api/v1/products  (session cookie + store pick)
- PAK'nSAVE       : api-prod.paknsave.co.nz/v1/edge/...    (anonymous guest token)
- New World       : api-prod.newworld.co.nz/v1/edge/...    (anonymous guest token)

These are unofficial endpoints: they can change without notice, so every call
fails soft (returns []) and callers keep whatever data they already have.
Keep request volume low (one scan a day + on-demand ingredient lookups).
"""
from __future__ import annotations

import asyncio
import math
import re
from typing import Any

import httpx

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
TIMEOUT = 20.0
SEARCH_PARALLEL = 4  # searches at once per store (kept low to be polite to the chains)

WW_SITE = "https://www.woolworths.co.nz"
FOODSTUFFS = {
    "paknsave": ("https://www.paknsave.co.nz", "https://api-prod.paknsave.co.nz"),
    "newworld": ("https://www.newworld.co.nz", "https://api-prod.newworld.co.nz"),
}


def match_key(name: str) -> str:
    """'Chicken thighs' -> 'chicken thighs': links one ingredient across stores."""
    return " ".join(re.findall(r"[a-z0-9]+", name.lower()))


def chain_of(store_name: str) -> str | None:
    """Map our stores.name to a chain key."""
    n = re.sub(r"[^a-z]", "", store_name.lower())
    if "paknsave" in n:
        return "paknsave"
    if "newworld" in n:
        return "newworld"
    if "woolworths" in n or "countdown" in n:
        return "woolworths"
    return None


# ── unit price helpers ──────────────────────────────────────────────────────

def _per_100(price: float | None, qty: float | None, uom: str | None) -> float | None:
    """Convert a comparative price to $ per 100g / 100ml (or per each)."""
    if price is None or not qty or not uom:
        return None
    u = uom.strip().lower()
    if u in ("kg", "l"):
        return round(price / (qty * 10), 3)
    if u in ("g", "ml"):
        return round(price * 100 / qty, 3)
    if u in ("ea", "each", "pk", "pack"):
        return round(price / qty, 3)
    return None


def _unit_label(uom: str | None) -> str | None:
    u = (uom or "").strip().lower()
    if u in ("kg", "g"):
        return "100g"
    if u in ("l", "ml"):
        return "100ml"
    if u in ("ea", "each", "pk", "pack"):
        return "ea"
    return None


def _parse_measure(measure: str | None) -> tuple[float | None, str | None]:
    """'100g' -> (100, 'g'); '1kg' -> (1, 'kg'); '1ea' -> (1, 'ea')."""
    if not measure:
        return None, None
    m = re.match(r"\s*([\d.]+)\s*([a-zA-Z]+)", measure)
    if not m:
        return None, None
    return float(m.group(1)), m.group(2)


_SHELF_GUESS = [
    (("meat", "poultry", "chicken", "seafood", "fish", "mince", "lamb", "beef", "pork"), 3, True),
    (("bakery", "bread"), 5, True),
    (("fruit", "vegetable", "salad", "produce"), 6, False),
    (("milk", "dairy", "chilled", "cheese", "yoghurt", "eggs"), 10, False),
    (("frozen",), 180, True),
    (("pantry", "snack", "drink", "beverage", "canned", "baking", "breakfast", "confectionery",
      "household", "cleaning", "health", "beauty", "pet", "baby", "liquor", "beer", "wine"), 180, False),
]


def guess_shelf_life(category: str, name: str = "") -> tuple[int, bool]:
    """Cheap heuristic shelf life (days) + freezable flag when Gemini is not available."""
    text = f"{category} {name}".lower()
    for words, days, freezable in _SHELF_GUESS:
        if any(w in text for w in words):
            return days, freezable
    return 7, False


# ── Woolworths ──────────────────────────────────────────────────────────────

class Woolworths:
    def __init__(self, client: httpx.AsyncClient, suburb: str, ext_id: str | None = None):
        self.c = client
        self.suburb = suburb.lower()
        self.ext_id = ext_id
        self.h = {"x-requested-with": "OnlineShopping.WebApp", "Accept": "application/json"}
        self.ready = False

    async def _setup(self) -> None:
        if self.ready:
            return
        await self.c.get(WW_SITE + "/")
        address_id = int(self.ext_id) if self.ext_id and self.ext_id.isdigit() else None
        if address_id is None:
            r = await self.c.get(WW_SITE + "/api/v1/addresses/pickup-addresses", headers=self.h)
            r.raise_for_status()
            stores = [s for a in r.json().get("storeAreas", []) for s in a.get("storeAddresses", [])]
            match = next((s for s in stores if self.suburb in s.get("name", "").lower()), None)
            address_id = match["id"] if match else None
        if address_id is not None:
            # Prices follow the chosen pick-up store
            await self.c.put(
                WW_SITE + "/api/v1/fulfilment/my/pickup-addresses",
                headers=self.h, json={"addressId": address_id},
            )
        self.ready = True

    @staticmethod
    def _norm(p: dict) -> dict | None:
        if p.get("type") != "Product":
            return None
        price = p.get("price") or {}
        sale = price.get("salePrice")
        if not sale:
            return None
        orig = price.get("originalPrice") or sale
        size = p.get("size") or {}
        qty, uom = _parse_measure(size.get("cupMeasure"))
        unit = _per_100(size.get("cupPrice"), qty, uom)
        dept = (p.get("departments") or [{}])[0].get("name") or "Grocery"
        name = " ".join(w.capitalize() for w in (p.get("name") or "").split())
        note = None
        multi = (p.get("productTag") or {}).get("multiBuy")
        if multi and multi.get("quantity") and multi.get("value"):
            note = f"{multi['quantity']} for ${multi['value']:.2f}"
        if price.get("isClubPrice"):
            note = ((note + " · ") if note else "") + "Everyday Rewards price"
        disc = price.get("savePercentage")
        if not disc and orig > sale:
            disc = round((orig - sale) / orig * 100, 1)
        return {
            "ext_id": f"ww:{p.get('sku')}",
            "name": name,
            "brand": (p.get("brand") or "").title() or None,
            "category": dept,
            "aisle": dept,
            "pack_size": size.get("volumeSize") or p.get("unit"),
            "pack_price": round(float(sale), 2),
            "was_price": round(float(orig), 2) if orig and orig > sale else None,
            "unit_price": unit if unit is not None else round(float(sale), 2),
            "is_special": bool(price.get("isSpecial")),
            "discount_pct": float(disc) if disc else None,
            "special_ends": price.get("promotionEndDate"),
            "promo_note": note,
            "image_url": (p.get("images") or {}).get("big") or (p.get("images") or {}).get("small"),
            "unit_label": _unit_label(uom) if unit is not None else None,
        }

    async def _products(self, params: dict, limit: int) -> list[dict]:
        await self._setup()
        out: list[dict] = []
        page = 1
        while len(out) < limit and page <= 10:
            r = await self.c.get(
                WW_SITE + "/api/v1/products", headers=self.h,
                params={**params, "size": "48", "page": str(page), "inStockProductsOnly": "false"},
            )
            r.raise_for_status()
            items = (r.json().get("products") or {}).get("items") or []
            if not items:
                break
            out.extend(x for x in (self._norm(i) for i in items) if x)
            page += 1
        return out[:limit]

    async def specials(self, limit: int) -> list[dict]:
        return [p for p in await self._products({"target": "specials"}, limit) if p["is_special"]]

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        return await self._products({"target": "search", "search": query}, limit)


# ── Foodstuffs (PAK'nSAVE + New World) ──────────────────────────────────────

class Foodstuffs:
    def __init__(self, client: httpx.AsyncClient, chain: str, suburb: str, ext_id: str | None = None):
        self.c = client
        self.site, self.api = FOODSTUFFS[chain]
        self.chain = chain
        self.suburb = suburb.lower()
        self.ext_id = ext_id
        self.h: dict[str, str] = {}
        self.store_id: str | None = None

    async def _setup(self) -> None:
        if self.store_id:
            return
        r = await self.c.post(
            self.site + "/api/user/get-current-user",
            headers={"Content-Type": "application/json"}, content="{}",
        )
        r.raise_for_status()
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}", "Content-Type": "application/json"}
        if self.ext_id:
            self.store_id = self.ext_id
            return
        r = await self.c.get(self.api + "/v1/edge/store", headers=self.h)
        r.raise_for_status()
        stores = r.json().get("stores", [])
        match = next(
            (s for s in stores if self.suburb in (s.get("name", "") + " " + s.get("address", "")).lower()),
            None,
        )
        if not match:
            raise RuntimeError(f"{self.chain}: no store found for suburb '{self.suburb}'")
        self.store_id = match["id"]

    def _norm(self, p: dict) -> dict | None:
        single = p.get("singlePrice") or {}
        base_c = single.get("price")
        if not base_c:
            return None
        promos = p.get("promotions") or []
        best = next((x for x in promos if x.get("bestPromotion")), promos[0] if promos else None)
        price_c, note, comp, card = base_c, None, single.get("comparativePrice"), False
        if best and best.get("rewardValue"):
            thr = max(1, int(best.get("threshold") or 1))
            per = best["rewardValue"] / thr
            if per <= base_c:
                price_c = per
                comp = best.get("comparativePrice") or comp
                card = bool(best.get("cardDependencyFlag"))
                if thr > 1:
                    note = f"{thr} for ${best['rewardValue'] / 100:.2f}"
                if card:
                    note = ((note + " · ") if note else "") + ("Clubcard price" if self.chain == "newworld" else "Club price")
        disc = round((base_c - price_c) / base_c * 100, 1) if price_c < base_c else None
        unit, label = None, None
        if comp:
            unit = _per_100(comp.get("pricePerUnit", 0) / 100, comp.get("unitQuantity"), comp.get("unitQuantityUom"))
            label = _unit_label(comp.get("unitQuantityUom")) if unit is not None else None
        tree = (p.get("categoryTrees") or [{}])[0]
        price = round(price_c / 100, 2)
        return {
            "ext_id": f"{self.chain}:{p.get('productId')}",
            "name": p.get("name") or "",
            "brand": p.get("brand"),
            "category": tree.get("level1") or tree.get("level0") or "Grocery",
            "aisle": tree.get("level0") or "Grocery",
            "pack_size": p.get("displayName"),
            "pack_price": price,
            "was_price": round(base_c / 100, 2) if price_c < base_c else None,
            "unit_price": unit if unit is not None else price,
            "is_special": bool(promos),
            "discount_pct": disc,
            "special_ends": None,
            "promo_note": note,
            "image_url": f"https://a.fsimg.co.nz/product/retail/fan/image/200x200/{str(p.get('productId', '')).split('-')[0]}.png",
            "unit_label": label,
        }

    async def _search(self, query: str, promo_only: bool, limit: int) -> list[dict]:
        await self._setup()
        sid = self.store_id
        filters = f"stores:{sid}" + (f" AND onPromotion:{sid}" if promo_only else "")
        out: list[dict] = []
        page = 0
        per_page = min(50, max(limit, 5))
        while len(out) < limit and page < 10:
            body = {
                "algoliaQuery": {
                    "attributesToHighlight": [], "attributesToRetrieve": ["productID"], "facets": [],
                    "filters": filters, "hitsPerPage": per_page, "page": page, "query": query,
                    "analyticsTags": ["fs#WEB:desktop"],
                },
                "algoliaFacetQueries": [], "storeId": sid, "hitsPerPage": per_page, "page": page,
                "sortOrder": "NI_POPULARITY_ASC", "tobaccoQuery": False,
                "precisionMedia": {"adDomain": "SEARCH_PAGE", "adPositions": [],
                                   "publishImpressionEvent": False, "disableAds": True},
            }
            r = await self.c.post(self.api + "/v1/edge/search/paginated/products", headers=self.h, json=body)
            r.raise_for_status()
            d = r.json()
            items = d.get("products") or []
            out.extend(x for x in (self._norm(i) for i in items) if x)
            page += 1
            if not items or page >= (d.get("totalPages") or 0):
                break
        return out[:limit]

    async def specials(self, limit: int) -> list[dict]:
        return await self._search("", True, limit)

    async def search(self, query: str, limit: int = 5) -> list[dict]:
        return await self._search(query, False, limit)


# ── public API ──────────────────────────────────────────────────────────────

def _make(chain: str, client: httpx.AsyncClient, store: dict):
    """store: a stores-table row {name, suburb, ext_id?}; ext_id is the chain's own store id."""
    suburb, ext_id = store.get("suburb") or "", store.get("ext_id")
    if chain == "woolworths":
        return Woolworths(client, suburb, ext_id)
    return Foodstuffs(client, chain, suburb, ext_id)


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=TIMEOUT, follow_redirects=True, headers={"User-Agent": UA})


async def fetch_specials(stores: list[dict], limit_per_store: int = 120) -> dict[int, list[dict] | None]:
    """
    stores: [{"id", "name", "suburb"}]. Returns {store_id: [items]} with None for a
    store whose fetch failed (so the caller can keep its old data).
    """
    async def one(s: dict):
        chain = chain_of(s["name"])
        if not chain:
            return s["id"], None
        async with _client() as c:
            try:
                return s["id"], await _make(chain, c, s).specials(limit_per_store)
            except Exception as e:  # network / API change / blocked
                print(f"[live] {s['name']} {s['suburb']} specials failed: {e}")
                return s["id"], None

    return dict(await asyncio.gather(*(one(s) for s in stores)))


_QTY = re.compile(r"([\d.]+)\s*(kg|g|ml|l)\b", re.I)


def _grams(text: str | None) -> float | None:
    """'600g' -> 600, '1.5kg' -> 1500, '400ml jar' -> 400, '2l' -> 2000 (ml ~ g)."""
    m = _QTY.search(text or "")
    if not m:
        return None
    n, u = float(m.group(1)), m.group(2).lower()
    return n * 1000 if u in ("kg", "l") else n


def cost_for(item: dict, need: str | None) -> float:
    """
    What it really costs to buy `need` (e.g. '600g') of this product:
    whole packs for packed goods, price x weight for goods sold by the kg.
    Count-type needs ('1 head', '6 pack') just cost one pack.
    """
    price = float(item.get("pack_price") or 0)
    need_g = _grams(need)
    if not need_g:
        return price
    size = (item.get("pack_size") or "").lower()
    per_weight = size.strip() in ("kg", "per kg") or "min order" in size or " - " in size
    if per_weight and item.get("unit_label") in ("100g", "100ml"):
        min_g = _grams(size) or 0
        return round(float(item["unit_price"]) * max(need_g, min_g) / 100, 2)
    pack_g = _grams(size)
    if pack_g:
        return round(math.ceil(need_g / pack_g - 1e-9) * price, 2)
    return price


# NZ shelf names for recipe words
_SYNONYMS = {"zucchini": "courgette", "scallion": "spring onion",
             "tortilla wraps": "tortilla", "coleslaw mix": "coleslaw"}
_OFF_TOPIC = ("pet", "dog", "cat", "baby food", "treats", "infant")
# A product that is a *flavour of* or *sauce for* the ingredient, not the ingredient
_SIDE_WORDS = ("dressing", "sauce", "mix", "gravy", "crackers", "chips", "flavour", "flavoured",
               "stock", "seasoning", "nuggets", "puree", "pureed", "soup", "noodles", "snack")


def search_term(query: str) -> str:
    q = query.lower()
    for a, b in _SYNONYMS.items():
        q = re.sub(rf"\b{a}\b", b, q)
    return q


def _match_score(query: str, p: dict) -> float:
    """Share of the query's words found in the product name; 0 = not a match."""
    q = search_term(query)
    words = [w for w in re.findall(r"[a-z]+", q) if len(w) > 2]
    text = f"{p.get('name', '')} {p.get('category', '')} {p.get('aisle', '')}".lower()
    # Pet food / baby food only when the recipe asks for it
    if any(re.search(rf"\b{t}s?\b", text) for t in _OFF_TOPIC) and not any(t in q for t in _OFF_TOPIC):
        return 0.0
    name = p.get("name", "").lower()
    if re.search(r"\d+\s*\+?\s*months", name):  # baby food, e.g. '6+ Months'
        return 0.0
    if any(re.search(rf"\b{w}\b", name) for w in _SIDE_WORDS if w not in q):
        return 0.0
    if not words:
        return 1.0
    matched = [w for w in words if w.rstrip("s") in name]
    if len(matched) == len(words):
        return 1.0
    # Partial match only for 3+ word names: all but one word, including the longest
    longest = max(words, key=len)
    if len(words) >= 3 and len(matched) >= len(words) - 1 and longest in matched:
        return len(matched) / len(words)
    return 0.0


async def search_many(stores: list[dict], queries: list[str],
                      needs: dict[str, str] | None = None) -> dict[str, dict[int, dict | None]]:
    """
    For each query, the cheapest relevant product per store:
    {query: {store_id: item | None}}. One session per store, stores in parallel.
    With needs={query: '600g'} "cheapest" means cheapest to buy that amount
    (item gets a 'need_cost'); otherwise lowest unit price.
    """
    needs = needs or {}
    out: dict[str, dict[int, dict | None]] = {q: {} for q in queries}

    async def one(s: dict):
        chain = chain_of(s["name"])
        if not chain:
            return
        async with _client() as c:
            api = _make(chain, c, s)
            try:
                await api._setup()  # one sign-in / store pick, then searches run side by side
            except Exception as e:
                print(f"[live] {s['name']} setup failed: {e}")
                for q in queries:
                    out[q][s["id"]] = None
                return
            gate = asyncio.Semaphore(SEARCH_PARALLEL)

            async def lookup(q: str):
                async with gate:
                    try:
                        found = await api.search(search_term(q), 12)
                    except Exception as e:
                        print(f"[live] {s['name']} search '{q}' failed: {e}")
                        found = []
                scored = [(h, _match_score(q, h)) for h in found]
                top = max((sc for _, sc in scored), default=0.0)
                # keep only the best-matching names (all words beat half the words)
                hits = [h for h, sc in scored if sc > 0 and sc == top]
                if not hits:
                    out[q][s["id"]] = None
                    return
                if q in needs:
                    for h in hits:
                        h["need_cost"] = cost_for(h, needs[q])
                    out[q][s["id"]] = min(hits, key=lambda h: (h["need_cost"], h["unit_price"]))
                else:
                    # unit_price is $/100g, $/100ml or $/each, so compare on that
                    out[q][s["id"]] = min(hits, key=lambda h: (h["unit_price"], h["pack_price"]))

            await asyncio.gather(*(lookup(q) for q in queries))

    await asyncio.gather(*(one(s) for s in stores))
    return out


async def search_products(stores: list[dict], query: str, per_store: int = 8) -> list[dict]:
    """Product search across all stores: relevant hits, each tagged with `_store`."""
    async def one(s: dict) -> list[dict]:
        chain = chain_of(s["name"])
        if not chain:
            return []
        async with _client() as c:
            try:
                found = await _make(chain, c, s).search(search_term(query), per_store * 2)
            except Exception as e:
                print(f"[live] {s['name']} search '{query}' failed: {e}")
                return []
        hits = [h for h in found if _match_score(query, h) > 0] or found
        return [dict(h, _store=s["id"]) for h in hits[:per_store]]

    groups = await asyncio.gather(*(one(s) for s in stores))
    return [h for g in groups for h in g]


async def search_cheapest(stores: list[dict], query: str) -> dict[int, dict | None]:
    """Search each store for `query`; return the cheapest relevant hit per store."""
    return (await search_many(stores, [query]))[query]
