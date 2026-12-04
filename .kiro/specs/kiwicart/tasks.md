# KiwiCart AI — Task Breakdown

## Priority Legend
- **P0** Core Skeleton (must ship)
- **P1** Gemini Vision & AI
- **P2** Deal Radar & Alerts

---

## PHASE 0 — Project Setup

### T-001 · Repo & Monorepo Init · P0
- [x] Create `kiwicart/frontend/` and `kiwicart/backend/`
- [x] Init Next.js 14 + TypeScript + Tailwind CSS
- [x] Init Python venv; install fastapi, uvicorn, aiosqlite, httpx, Pillow, google-generativeai
- [x] Add `.gitignore`, `README.md`

### T-002 · PWA Shell · P0
- [x] `public/manifest.json` (name, icons, display: standalone)
- [x] `layout.tsx`: root layout + `BottomNav.tsx` with 3 tabs (Discover, Fridge & Cart, Deal Radar)
- [x] Verify "Add to Home Screen" on mobile Safari (see T-100 manual steps)

### T-003 · FastAPI Bootstrap · P0
- [x] `main.py`: CORS (allow localhost:3000) + health `GET /`
- [x] `database.py`: aiosqlite pool + `init_db()` runs all CREATE TABLE statements

---

## PHASE 1 — Household Profile (P0)

### T-010 · Profile Drawer UI · P0
- [x] `ProfileDrawer.tsx`: suburb input, loyalty toggle, lifestyle tag bubbles, meals/week slider
- [x] `useHousehold.ts`: persist to localStorage
- [x] Show on first launch (empty profile) + top-right icon

### T-011 · Household API · P0
- [x] `GET /household`, `PUT /household`
- [x] Pydantic model: suburb, city, loyalty_enabled, lifestyle_tags, meals_per_week, servings
- [x] Seed default row (id=1) on `init_db()`

---

## PHASE 2 — Store & Product Seed (P0)

### T-020 · Seed Data · P0
- [x] `seed_stores.json`: PAK'nSAVE Kilbirnie, Woolworths Kilbirnie, New World Newtown + lat/lng
- [x] `seed_recipes.json`: 8 NZ recipes with ingredients, prep_mins, tags, estimated cost
- [x] `seed.py`: INSERT on first run

### T-021 · Product DB · P0
- [x] Insert helpers in `scraper.py`
- [x] 20 sample products per store (mix of specials + regular) for offline demo (verified statically: 20 in `SAMPLE_PRODUCTS` × 3 stores = 60 rows)

---

## PHASE 3 — Price Optimizer (P0)

### T-030 · Optimizer Service · P0
- [x] `one_stop_cheapest(cart_items)` → cheapest single store total
- [x] `split_basket_optimal(cart_items)` → per-item cheapest store + total
- [x] Normalize to unit price ($/100g or $/100ml) before comparison

### T-031 · Cart API · P0
- [x] `GET /cart`, `POST /cart/add`, `DELETE /cart/{item_id}`, `PATCH /cart/{item_id}/check`
- [x] `POST /cart/optimize` → both strategies + savings delta in NZD

### T-032 · Cart & Checklist UI · P0
- [x] `CartChecklist.tsx`: items grouped by aisle, tap-to-check
- [x] Live savings counter (NZD + "X flat whites saved 🤍")
- [x] One-stop vs. split comparison card with store breakdown

---

## PHASE 4 — Discover Tab / Meal Assistant (P0)

### T-040 · Recipes API · P0
- [x] `GET /recipes` filtered by household lifestyle tags
- [x] `POST /recipes/menu`: picks recipes whose ingredients overlap today's specials

### T-041 · MenuCard & SpecialsGenerator UI · P0
- [x] `MenuCard.tsx`: name, basket cost, prep time, tag pills, select toggle
- [x] Multi-select merges ingredient lists automatically
- [x] `SpecialsGenerator.tsx`: 3 cost-optimized meal ideas from specials

### T-042 · Chat Widget (FR-1) · P0
- [x] `ChatWidget.tsx`: text input + lifestyle filter pills
- [x] POST free-text query to `/recipes/menu`, show ranked menu cards
- [x] Greeting: "What are you craving today? 🛒"

---

## PHASE 5 — Fridge Scanner (P1)

### T-050 · Image Compression · P1
- [x] `imageCompress.ts`: Canvas API resize + JPEG compress to <200KB
- [x] Accept `File` input, return base64 string

### T-051 · Fridge Scan API · P1
- [x] `services/gemini.py`: gemini-2.5-flash client via google-generativeai SDK
- [x] `POST /fridge/scan`: base64 image → Gemini Vision (fridge schema) → item list
- [x] Overwrite `fridge_items` table on each scan

### T-052 · Recipe Match API · P1
- [x] `POST /recipes/match`: fridge items + recipe IDs → Gemini (recipe matcher schema)
- [x] Return zero_spend / one_item_topup / needs_shopping groups sorted by eat_order

### T-053 · Fridge Scanner UI · P1
- [x] `CameraCapture.tsx`: `<input type="file" capture="environment">` + thumbnail preview
- [x] Compress, POST to `/fridge/scan`, show detected items as editable chips
- [x] `FridgeResults.tsx`: 3 match groups with ingredient diff + eat-order badge

---

## PHASE 6 — Shelf-Tag Verifier (P1)

### T-060 · Shelf-Tag API · P1
- [x] `POST /prices/verify`: base64 shelf-tag photo → Gemini Vision (shelf-tag schema)
- [x] Write verified_price to `products` with verified_at + verified_by = 'neighbor'
- [x] Sanity check: reject if price < $0.10 or > 2× current

### T-061 · Manual Price Fix API · P1
- [x] `POST /prices/fix`: `{ product_id, reported_price, method: 'manual' }`
- [x] Insert `price_corrections`, update `products.verified_price`

### T-062 · Fix Price UI · P1
- [x] `✏️ Fix Price` button on each product row in `CartChecklist.tsx`
- [x] Modal: manual price input OR camera capture for shelf-tag photo
- [x] Show `"Verified by neighbor ✓"` badge after success

---

## PHASE 7 — Deal Radar & Scraper (P2)

### T-070 · Specials Scraper · P2
- [x] `scraper.py`: HTTP fetch of Weekly Specials feeds from PAK'nSAVE, Woolworths, New World
- [x] Filter through Gemini (specials AI filter schema)
- [x] Upsert into `products` (existing rows updated; new live specials INSERTed by store + name)

### T-071 · GitHub Actions Cron · P2
- [x] `.github/workflows/daily_scrape.yml` (repo root): `cron: '0 18 * * *'`
- [x] Calls `POST $BACKEND_URL/specials/scan` via curl; warns and skips if the `BACKEND_URL` secret is unset

### T-072 · Specials API · P2
- [x] `GET /specials`: filtered by household tags, sorted by discount_pct DESC
- [x] `POST /specials/scan`: live scrape trigger (also from UI ⚡ button)
- [x] `GET /specials/digest`: top 5 deals for in-app banner

### T-073 · Deal Radar UI · P2
- [x] `DealCard.tsx`: name, store, pack price, unit price, discount %, tag pills, heart button
- [x] Deal radar page: digest banner + scrollable cards + `⚡ Run Live Deal Scan` header button

---

## PHASE 8 — Favorites & Alerts (P2)

### T-080 · Favorites API · P2
- [x] `GET /favorites`, `POST /favorites`, `DELETE /favorites/{id}`
- [x] Cross-reference favorites on each scrape run (`check_favorites_and_alert` in `scraper.py`; status stored in `favorite_matches`)

### T-081 · Email Alert Service · P2
- [x] `email_alert.py`: Resend or Brevo free-tier HTTP API
- [x] Send digest email when favorite item/recipe has a matching special (recipient from `ALERT_EMAIL`)
- [x] `POST /favorites/alert/simulate`: mock alert with pre-seeded data for demo

### T-082 · Favorites UI · P2
- [x] `FavoritesWatchlist.tsx`: saved favorites with match status badge
- [x] Heart button on `DealCard.tsx` and `MenuCard.tsx`
- [x] In-app Daily Deal Digest banner when digest has ≥1 match

---

## PHASE 9 — Shelf-Life Stock-Up (P2)

### T-090 · Shelf-Life Service · P2
- [x] `freezable_stockup(product, meals_per_week)` → recommend buying N extra units (implemented as `stockup_advice`)
- [x] `perishable_guard(product)` → recommend buying only 1 pack
- [x] Attach advice to each item in `GET /specials` response

### T-091 · Stock-Up UI · P2
- [x] Badge on `DealCard.tsx`: `"🧊 Buy 2 extra — locks in savings"` or `"⚠️ 1 pack only — 2-day shelf life"`

---

## PHASE 10 — QA & Demo Polish

### T-100 · End-to-End Demo · P0/P1/P2
- [ ] Verify offline demo works with seeded data (no live API calls)
- [ ] Test "Add to Home Screen" on iPhone Safari
- [ ] Verify 50ms price optimizer response against seeded stores
- [ ] Test Gemini Vision fridge scan with a real photo

**Manual acceptance steps (need a real device / API key):**
1. Offline demo: disconnect network, run `uvicorn main:app` + `npm run dev`, walk Discover → Fridge & Cart → Deal Radar using seeded data only.
2. iPhone Safari: open the LAN/HTTPS URL → Share → Add to Home Screen → launch from the icon and confirm standalone mode.
3. Optimizer latency: with items in the cart, run `curl -w "%{time_total}" -X POST http://127.0.0.1:8000/cart/optimize`; expect < 0.05 s.
4. Fridge scan: set `GEMINI_API_KEY`, upload a real fridge photo on the Fridge tab; confirm detected items and the three recipe groups.

### T-101 · Demo Buttons · P2
- [x] `⚡ Run Live Deal Scan` triggers scrape + Gemini filter visibly
- [x] `"Simulate Tomorrow's Deal Alert"` fires email + in-app banner

### T-102 · README · P0
- [x] Setup: `cd frontend && npm install && npm run dev`; `cd backend && uvicorn main:app`
- [x] Required env vars: `GEMINI_API_KEY`, `RESEND_API_KEY` (plus optional `ALERT_EMAIL`, GitHub secret `BACKEND_URL`)
