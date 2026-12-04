"""Home-page categories, matched against the chains' own aisle / category names."""
from __future__ import annotations

CATEGORIES: list[dict] = [
    {"key": "fruit-veg", "label": "Fruit & Veg", "words": ["fruit", "veg"]},
    {"key": "meat", "label": "Meat & Seafood", "words": ["meat", "poultry", "seafood", "chicken", "fish"]},
    {"key": "dairy", "label": "Dairy & Eggs", "words": ["dairy", "milk", "cheese", "egg", "yoghurt", "butter", "cream", "fridge", "deli"]},
    {"key": "bakery", "label": "Bakery", "words": ["bakery", "bread"]},
    {"key": "pantry", "label": "Pantry", "words": ["pantry", "canned", "baking", "breakfast", "cereal", "pasta", "rice", "sauce"]},
    {"key": "frozen", "label": "Frozen", "words": ["frozen"]},
    {"key": "drinks", "label": "Drinks", "words": ["drink", "beverage", "juice", "water", "soft"]},
    {"key": "snacks", "label": "Snacks", "words": ["snack", "confectionery", "chocolate", "chips", "biscuit", "lollies"]},
    {"key": "household", "label": "Household", "words": ["household", "cleaning", "laundry", "toilet", "kitchen"]},
]
BY_KEY = {c["key"]: c for c in CATEGORIES}
BY_KEY["dairy"]["label"] = "Dairy & Fridge"        # the chiller: milk, cheese, eggs, dips, ready meals
BY_KEY["household"]["label"] = "Household & Body"  # cleaning, health, beauty, baby, pets

_SNACK_SUB = ("chocolate", "sweets", "confectionery", "lollies", "biscuits", "chips", "nuts & snacks",
              "snacks", "muesli bars", "popcorn")
_SNACK_NAME = (" chocolate", "choc ", " chips", "biscuit", "cookie", "lollies", "lolly", "gummies", "gummy",
               "candy", "licorice", "marshmallow", "popcorn", "crackers", " jelly beans", "sour jelly", "mints",
               "muesli bar", "snack bar", "pretzel", "rice cakes", "corn chips", "toffee", "fudge",
               "burger rings", "twisties", "crisps", "doritos", "pringles", "grain waves", "cheezels", "sourz",
               "pascall", "allens", "eskimos", "pineapple lumps", "jaffas", "m&m", "skittles", "nougat")
_DRINK_NAME = ("juice", "kombucha", "ginger beer", "latte", "smoothie", "iced coffee", "iced tea", "soft drink",
               "energy drink", "sparkling", "cola", "lemonade", "water ")
_DAIRY_NAME = ("milk", "cheese", "yoghurt", "yogurt", "butter", " cream", "eggs", "custard", "dip ", "hummus")
_MEAT_NAME = ("bacon", "ham ", "salami", "sausage", "chorizo", "pastrami", "prosciutto", "chicken breast")


def home_category(category: str | None, subcategory: str | None, name: str | None) -> str | None:
    """The one home-page category a product belongs to (None: none fits, e.g. alcohol)."""
    c = (category or "").lower()
    s = (subcategory or "").lower()
    n = f" {(name or '').lower()} "
    has = lambda text, words: any(w in text for w in words)  # noqa: E731

    if (c.startswith("frozen") or "ice cream" in s or has(n, (" ice cream", " ice creams", "ice block", "icy pole"))
            or "frozen" in n and c in ("dinner", "pantry", "")):
        return "frozen"
    if has(c, ("baby", "toddler", "child")) and (
            "food" in s or has(n, ("pouch", "puree", "purée", " oat", "yoghurt", "rusk", "formula", "custard",
                                    "snack", "cereal", "biscuit", "fruit"))):
        return "pantry"  # baby food is food
    if c.startswith("fruit"):
        return "fruit-veg"
    if has(c, ("meat", "poultry", "seafood", "fish")) or "deli meats" in s:
        return "meat"
    if c == "bakery":
        return "bakery"
    if has(c, ("beer", "wine", "cider", "liquor", "spirits")):
        return None  # alcohol: no tile
    if "drink" in c:
        return "drinks"
    if c.startswith("snacks"):
        return "pantry" if "easy meals" in s or "meal kit" in s else "snacks"
    if has(s, _SNACK_SUB):
        return "snacks"
    if c.startswith("fridge"):
        if has(n, _DRINK_NAME) or "drinks" in s or "juice" in s:
            return "drinks"
        if c == "fridge & deli" and has(n, _MEAT_NAME):  # Woolworths: no sub-category to go by
            return "meat"
        return "dairy"
    if has(c, ("household", "cleaning", "health", "body", "beauty", "baby", "child", "toddler", "pet")):
        return "household"
    if c in ("pantry", "dinner") or c.startswith("pantry"):
        if has(n, _SNACK_NAME):
            return "snacks"
        if c == "dinner":  # Woolworths 'Dinner': cakes, frozen meals, pizzas, casseroles
            return "bakery" if " cake" in n or "muffin" in n else "pantry"
        return "pantry"
    # Christmas / Featured / sale lists: go by the name
    if has(n, _SNACK_NAME):
        return "snacks"
    if has(n, _DRINK_NAME):
        return "drinks"
    if has(n, _DAIRY_NAME):
        return "dairy"
    return None


async def assign_home_categories(db, only_missing: bool = True) -> int:
    """Store home_category() in catalog_products.home_cat (new products after a crawl, or all)."""
    async with db.execute("PRAGMA table_info(catalog_products)") as cur:
        if "home_cat" not in {r[1] for r in await cur.fetchall()}:
            await db.execute("ALTER TABLE catalog_products ADD COLUMN home_cat TEXT")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_catalog_home_cat ON catalog_products(home_cat)")
            only_missing = False
    sql = "SELECT id, category, subcategory, COALESCE(brand,'') || ' ' || name FROM catalog_products"
    if only_missing:
        sql += " WHERE home_cat IS NULL"
    async with db.execute(sql) as cur:
        rows = await cur.fetchall()
    # '' = looked at, no tile (so it is not looked at again)
    await db.executemany("UPDATE catalog_products SET home_cat=? WHERE id=?",
                         [(home_category(r[1], r[2], r[3]) or "", r[0]) for r in rows])
    await db.commit()
    return len(rows)


def sql_filter(key: str) -> tuple[str, list[str]]:
    """SQL condition (on table alias p) + params for one category key."""
    cat = BY_KEY.get(key)
    if not cat:
        return "1=1", []
    parts = " OR ".join(
        "lower(COALESCE(p.aisle,'') || ' ' || COALESCE(p.category,'')) LIKE ?" for _ in cat["words"]
    )
    return f"({parts})", [f"%{w}%" for w in cat["words"]]
