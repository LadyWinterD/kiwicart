"""
Find the same product at each store in the local price database (no web calls).

- PAK'nSAVE and New World share one Foodstuffs product list, so the same product id
  is matched exactly.
- Woolworths has its own list, so it is matched by name words + pack size.
"""
from __future__ import annotations

import re

_STOP = {"the", "and", "with", "for", "woolworths", "fresh", "pams", "essentials", "value", "nz", "new", "zealand"}


def words(name: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", (name or "").lower())
            if len(w) > 2 and w not in _STOP and not w.isdigit()}


def size_key(text: str | None) -> str:
    """'300ml' / '300mL' / '0.3L' -> '300ml'; '1kg' -> '1000g'; 'ea' -> 'ea'."""
    t = (text or "").lower().replace(" ", "")
    m = re.search(r"([\d.]+)(kg|g|ml|l)\b", t)
    if not m:
        return t
    n, u = float(m.group(1)), m.group(2)
    if u == "kg":
        n, u = n * 1000, "g"
    elif u == "l":
        n, u = n * 1000, "ml"
    return f"{n:g}{u}"


def score(a_name: str, a_size: str | None, b_name: str, b_size: str | None) -> float:
    wa, wb = words(a_name), words(b_name)
    if not wa or not wb:
        return 0.0
    s = len(wa & wb) / len(wa | wb)
    if size_key(a_size) and size_key(a_size) == size_key(b_size):
        s += 0.25
    return s


# Every product's name words, per group, kept in memory: finding "the same product in the other
# group's list" is then a set lookup instead of a scan of 68,000 names (about 1 ms instead of 130).
_INDEX: dict = {"max_id": None, "tokens": {}, "rows": {}}


async def _catalog_index(db) -> dict:
    async with db.execute("SELECT MAX(id) FROM catalog_products") as cur:
        max_id = (await cur.fetchone())[0]
    if _INDEX["max_id"] == max_id:
        return _INDEX
    tokens: dict[str, dict[str, set[int]]] = {}
    rows: dict[int, tuple[str, str | None]] = {}
    async with db.execute("SELECT id, source, brand, name, size_text FROM catalog_products") as cur:
        for pid, source, brand, name, size in await cur.fetchall():
            full = f"{brand or ''} {name}".strip()
            rows[pid] = (full, size)
            by_word = tokens.setdefault(source, {})
            for w in words(full):
                by_word.setdefault(w, set()).add(pid)
    _INDEX.update(max_id=max_id, tokens=tokens, rows=rows)
    return _INDEX


async def same_product_at_stores(db, catalog_id: int | None, name: str, size: str | None,
                                 stores: list[dict]) -> dict[int, dict]:
    """{store_id: {product_id (catalog), name, size, price_cents, promo...}} for each store that has it.

    1. The product itself, at every store of its own group that sells it.
    2. The other group (Woolworths for a Foodstuffs product, and back): the same product is found
       once in that group's product list (brand + name words + size), then its price is read at
       each of those stores. A store that does not sell that match shows as not sold.
    """
    from services.live_prices import chain_of

    out: dict[int, dict] = {}
    own_source = None
    if catalog_id:  # use the catalog's brand + name (cart rows may lack the brand)
        async with db.execute("SELECT brand, name, size_text, source FROM catalog_products WHERE id=?",
                              (catalog_id,)) as cur:
            c = await cur.fetchone()
        if c:
            name = f"{c[0] or ''} {c[1]}".strip()
            size = c[2] or size
            own_source = c[3]
    ids = [s["id"] for s in stores]
    if not ids:
        return out
    cols = """cp.id, cp.name, cp.brand, cp.size_text, cp.image_path, cp.source, p.price_cents, p.was_cents,
              p.promo_type, p.promo_qty, p.promo_total_cents"""

    async def prices_of(product_ids: list[int], at: list[int]) -> list[dict]:
        pm, sm = ",".join("?" * len(product_ids)), ",".join("?" * len(at))
        async with db.execute(
            f"""SELECT p.store_id, {cols} FROM store_prices p JOIN catalog_products cp ON cp.id = p.product_id
                WHERE p.product_id IN ({pm}) AND p.store_id IN ({sm})""", (*product_ids, *at)) as cur:
            return [dict(r) for r in await cur.fetchall()]

    # 1. the exact product, at every store that sells it
    if catalog_id:
        for r in await prices_of([catalog_id], ids):
            out[r.pop("store_id")] = {**r, "match": 1.0}

    # 2. stores of the other group: find the same product in that group's list, once
    source_of = {s["id"]: ("woolworths" if chain_of(s["name"]) == "woolworths" else "foodstuffs") for s in stores}
    ws = sorted(words(name), key=len, reverse=True)[:2]
    if not ws:
        return out
    index = await _catalog_index(db)
    for source in {source_of[i] for i in ids if i not in out and source_of[i] != own_source}:
        at = [i for i in ids if i not in out and source_of[i] == source]
        tokens = index["tokens"].get(source, {})
        cand_ids = set.intersection(*(tokens.get(w, set()) for w in ws))
        rows = index["rows"]
        scored = sorted(((score(name, size, rows[pid][0], rows[pid][1]), pid) for pid in cand_ids), reverse=True)
        good = [(sc, pid) for sc, pid in scored if sc >= 0.6][:6]
        if not good:
            continue
        rank = {pid: sc for sc, pid in good}
        best: dict[int, tuple[float, dict]] = {}
        for r in await prices_of([pid for _, pid in good], at):
            sid = r.pop("store_id")
            sc = rank[r["id"]]
            old = best.get(sid)
            if not old or sc > old[0] or (sc == old[0] and r["price_cents"] < old[1]["price_cents"]):
                best[sid] = (sc, r)
        for sid, (sc, r) in best.items():
            out[sid] = {**r, "match": round(sc, 2)}
    return out


def effective_cents(r: dict) -> int:
    """What one costs: member price for club deals (shown as the deal), else the shelf price."""
    if r.get("promo_type") == "club" and r.get("promo_total_cents"):
        return int(r["promo_total_cents"])
    return int(r["price_cents"])


def price_view(r: dict) -> dict:
    """One store's price for display: price, normal price, deal text (all in dollars)."""
    eff = effective_cents(r)
    was = None
    note = None
    if r.get("promo_type") == "club" and r.get("promo_total_cents"):
        was, note = r["price_cents"], "Member price"
    elif r.get("promo_type") == "multibuy" and r.get("promo_qty") and r.get("promo_total_cents"):
        note = f"{r['promo_qty']} for ${r['promo_total_cents'] / 100:.2f}"
    elif r.get("was_cents") and r["was_cents"] > eff:
        was = r["was_cents"]
    return {
        "price": round(eff / 100, 2),
        "was_price": round(was / 100, 2) if was and was > eff else None,
        "promo_note": note,
        "on_special": bool(r.get("promo_type")),
    }


async def prices_at_stores(db, catalog_id: int, name: str, size: str | None, stores: list[dict]) -> list[dict]:
    """[{store_id, store_name, catalog_id, product_name, pack_size, price, was_price, promo_note, cheapest}]
    for every store (price None when that store does not sell it)."""
    found = await same_product_at_stores(db, catalog_id, name, size, stores)
    rows = []
    for s in stores:
        m = found.get(s["id"])
        where = {"store_id": s["id"], "store_name": s.get("store_name") or s["name"],
                 "address": s.get("address"), "distance_km": s.get("distance_km")}
        if m:
            rows.append({**where, "catalog_id": m["id"], "product_name": m["name"], "pack_size": m["size_text"],
                         **price_view(m)})
        else:
            rows.append({**where, "catalog_id": None, "product_name": None, "pack_size": None, "price": None,
                         "was_price": None, "promo_note": None, "on_special": False})
    priced = [r for r in rows if r["price"] is not None]
    low = min((r["price"] for r in priced), default=None)
    for r in rows:
        r["cheapest"] = r["price"] is not None and len(priced) > 1 and r["price"] == low
    return rows
