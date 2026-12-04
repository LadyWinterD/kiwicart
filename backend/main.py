import asyncio
import mimetypes
import os
from datetime import date

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from database import init_db, get_db
from routers import household, specials, recipes, fridge, cart, favorites, prices, location, radar, catalog, family
from services.scraper import run_live_scrape
from services import areas, price_db, tenant
from fastapi.staticfiles import StaticFiles


async def _refresh_live_prices() -> None:
    """On start-up, replace sample prices / yesterday's prices with today's real ones."""
    db = await get_db()
    try:
        async with db.execute(
            """SELECT COUNT(*) FROM products
               WHERE COALESCE(source,'seed')='seed' OR scraped_at < ?""",
            (date.today().isoformat(),),
        ) as cur:
            stale = (await cur.fetchone())[0]
        if not stale:
            return
        summary = await run_live_scrape(db)
        print(f"[startup] live prices: {summary and {k: summary[k] for k in ('chains_live', 'items_upserted', 'sample_products_removed')}}")
    except Exception as e:
        print(f"[startup] live price refresh failed: {e}")
    finally:
        await db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    db = await get_db()
    try:
        await price_db.init_price_db(db)
        await price_db.mark_interrupted(db)
        # one home-page category per product (rules in services/categories.py; re-run each start)
        from services.categories import assign_home_categories
        n = await assign_home_categories(db, only_missing=False)
        print(f"[categories] {n} products sorted into home-page categories")
        # whole regions to crawl (every store of the three chains), e.g. KIWICART_REGIONS=wellington
        for region in filter(None, os.environ.get("KIWICART_REGIONS", "nz").split(",")):
            try:
                added = await price_db.add_region(db, region.strip())
                if added:
                    print(f"[prices] region {region}: {len(added)} new stores to crawl")
            except Exception as e:
                print(f"[prices] region {region}: store list failed: {e}")
        # a new household starts at the default area's nearest stores
        await areas.fix_woolworths_places(db)
        tenant.DEFAULT_STORES = await areas.default_stores(db)
        print(f"[stores] default area {tenant.DEFAULT_AREA['suburb']} ({areas.DEFAULT_RADIUS_KM:g} km): "
              f"{len(tenant.DEFAULT_STORES)} stores {tenant.DEFAULT_STORES}")
        # each household that chose a suburb: every store within its distance (new stores included)
        async with db.execute("SELECT id FROM household WHERE store_ids IS NOT NULL AND lat IS NOT NULL") as cur:
            for (h,) in await cur.fetchall():
                await areas.refresh_household(db, h)
        await db.commit()
        from services import recipe_library
        if not await recipe_library.has_prices(db, tenant.stores_key(tenant.DEFAULT_STORES)):
            asyncio.create_task(recipe_library.reprice_for(tenant.DEFAULT_STORES))
    finally:
        await db.close()
    task = None
    stop = asyncio.Event()
    crawler = None
    if os.environ.get("LIVE_PRICES", "1") != "0":
        task = asyncio.create_task(_refresh_live_prices())
        # local price database: specials daily, every product twice a week
        crawler = asyncio.create_task(price_db.scheduler(stop))
    yield
    stop.set()
    for t in (task, crawler):
        if t and not t.done():
            t.cancel()


app = FastAPI(
    title="KiwiCart AI API",
    description="Smart NZ Grocery Deal Radar & Fridge-to-Cart Optimizer",
    version="0.1.0",
    lifespan=lifespan,
    # the API list stays private now that the site is public; KIWICART_DOCS=1 turns it back on
    docs_url="/docs" if os.environ.get("KIWICART_DOCS") == "1" else None,
    redoc_url=None,
    openapi_url="/openapi.json" if os.environ.get("KIWICART_DOCS") == "1" else None,
)

# Households: the site is public (Tailscale Funnel). Every API call names its household
# with the family code in the X-Family-Code header (a first visit gets one from
# /family/start). Open: health check, starting or joining a household, product photos.
_OPEN_PATHS = {"/", "/family/start", "/family/join"}
# Things that cost money, call the supermarkets hard, or change what everyone sees:
# only the owner's household (1) may use them.
_OWNER_ONLY = ("/fridge", "/prices/fix", "/prices/verify", "/prices/crawl",
               "/recipes/ideas", "/recipes/images", "/recipes/match", "/recipes/menu", "/specials/scan",
               "/favorites/alert")


@app.middleware("http")
async def household_gate(request: Request, call_next):
    path = request.url.path
    if request.method == "OPTIONS" or path in _OPEN_PATHS or path.startswith("/product-images/"):
        return await call_next(request)
    db = await get_db()
    try:
        household_id = await family.household_for_code(db, request.headers.get("x-family-code") or "")
        store_ids = await areas.household_stores(db, household_id) if household_id is not None else None
    finally:
        await db.close()
    if household_id is None:
        return JSONResponse({"detail": "Family code needed"}, status_code=401)
    if household_id != tenant.OWNER and path.startswith(_OWNER_ONLY):
        return JSONResponse({"detail": "Not available yet"}, status_code=403)
    tenant.set_household(household_id)
    tenant.set_stores(store_ids)  # None: the default area's stores
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(household.router)
app.include_router(specials.router)
app.include_router(recipes.router)
app.include_router(fridge.router)
app.include_router(cart.router)
app.include_router(favorites.router)
app.include_router(prices.router)
app.include_router(location.router)
app.include_router(radar.router)
app.include_router(catalog.router)
app.include_router(family.router)


# One small picture per product, shared by every store (services/price_db.py)
mimetypes.add_type("image/webp", ".webp")  # Windows does not always know .webp
price_db.IMAGE_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/product-images", StaticFiles(directory=price_db.IMAGE_DIR), name="product-images")


@app.get("/prices/status", tags=["prices"])
async def prices_status():
    """When each store was last crawled, and how big the local price database is."""
    db = await get_db()
    try:
        async with db.execute(
            """SELECT s.store_name, r.kind, r.status, r.items, r.finished_at, r.error
               FROM scrape_runs r JOIN stores s ON s.id = r.store_id
               WHERE r.id IN (SELECT MAX(id) FROM scrape_runs GROUP BY store_id, kind)
               ORDER BY s.id, r.kind""") as cur:
            runs = [dict(r) for r in await cur.fetchall()]
        async with db.execute(
            """SELECT s.store_name, COUNT(*) AS items, SUM(p.promo_type IS NOT NULL) AS specials
               FROM store_prices p JOIN stores s ON s.id = p.store_id GROUP BY s.id""") as cur:
            stores = [dict(r) for r in await cur.fetchall()]
        async with db.execute(
            "SELECT COUNT(*), SUM(image_path IS NOT NULL) FROM catalog_products") as cur:
            n, imgs = await cur.fetchone()
        return {"stores": stores, "last_runs": runs, "products": n, "images": imgs}
    finally:
        await db.close()


@app.post("/prices/crawl", tags=["prices"])
async def prices_crawl(kind: str = "specials"):
    """Start a crawl now in the background ('specials' about 1-2 min, 'full' a few minutes)."""
    if kind not in ("specials", "full"):
        return {"started": False, "error": "kind must be 'specials' or 'full'"}
    asyncio.create_task(price_db.run(kind))
    return {"started": True, "kind": kind}


@app.get("/", tags=["health"])
async def health():
    return {"status": "ok", "app": "KiwiCart AI", "version": "0.1.0"}
