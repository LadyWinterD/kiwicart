# KiwiCart 🛒🧟

**Every supermarket in New Zealand, stitched into one shopping list.**

KiwiCart compares the real price of a product at every PAK'nSAVE, Woolworths and New World
near you, with each store's own price, address and distance. It was built for
**Kiroween 2026 (Frankenstein category)** with [Kiro](https://kiro.dev).

- Live app: [power-e.tail39a954.ts.net:8443](https://power-e.tail39a954.ts.net:8443) (runs on the author's PC, so it may be offline at times)
- Hackathon write-up: [KIROWEEN.md](KIROWEEN.md)
- Kiro specs and steering: [`.kiro/`](.kiro)

## What it does

| Page | What you get |
|---|---|
| **Home** | Search or browse 9 categories. Each product shows its cheapest store in your area, and every other store's price, address and distance. |
| **Recipes** | 100 recipes priced at your stores. Filter by cuisine, diet, effort, budget, or "only dishes with special prices". Tap an ingredient to pick the product. |
| **Shopping list** | One list for the whole family. Buy everything at one store or at the cheapest mix. Tick items off; a finished list folds into a dated trip you can buy again. |
| **Favourites** | The things you buy often, with today's price at each store and "add all to list". |
| **My household** | Suburb, distance (2–20 km, default 5), which stores you go to, and a 6-letter family code to share the list. No sign-in. |

## The monster's parts

| Part | Job |
|---|---|
| PAK'nSAVE + New World website API (Foodstuffs) | Products and per-store prices, guest token + paged search |
| Woolworths website API | Products and per-store prices, pick-up store session |
| Local SQLite price database | 388 stores, ~68,000 products, ~5.3 million store prices; one product row per chain group, one price row per store, history only when a price changes |
| Crawler (`backend/services/price_db.py`) | Specials daily, every product twice a week, stores that people use first, slows down on 429/403 |
| OpenStreetMap place list | Suburb search and store distances |
| TheMealDB + USDA MyPlate | The 100-recipe library, tidied once by Gemini |
| FastAPI | API, households, areas, matching the same product across chains |
| Next.js 14 PWA | Mobile-first UI |
| Tailscale Funnel | Public HTTPS link to a PC at home |

## Run it

```bash
# backend (Python 3.12)
cd backend
python -m venv ../venv && ../venv/Scripts/activate      # Windows; use bin/activate elsewhere
pip install -r requirements.txt
copy .env.example .env                                   # GEMINI_API_KEY is only needed to rebuild the recipe library
uvicorn main:app --host 127.0.0.1 --port 8000            # first start crawls the stores (hours for all of NZ)

# frontend
cd frontend
npm install
npm run build && npm run start -- -H 127.0.0.1 -p 3000
```

Open [http://127.0.0.1:3000](http://127.0.0.1:3000). The browser talks to the backend through Next's `/backend` proxy.

- `KIWICART_REGIONS=wellington` crawls only Wellington (faster first start); the default `nz` crawls the whole country.
- Crawl now: `python -m services.price_db specials` (or `full`) from `backend/`.
- The supermarket APIs are unofficial and can change. Requests are paced to be gentle.

## Data and credits

Suburb data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0.
Recipes from [TheMealDB](https://www.themealdb.com) and USDA MyPlate Kitchen (public domain), credited on each card.
Prices belong to the supermarkets; KiwiCart is not affiliated with Foodstuffs or Woolworths NZ.

MIT licensed. See [LICENSE](LICENSE).
