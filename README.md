# KiwiCart AI 🛒

**Smart NZ Grocery Deal Radar & Fridge-to-Cart Optimizer**

PAK'nSAVE · Woolworths · New World — Wellington pre-seeded, fully offline-capable demo.

---

## Quick Start

### 1 · Backend (FastAPI + SQLite)

```bash
cd D:\Shop\backend
python -m venv ..\venv          # already done if you followed Phase 0
..\venv\Scripts\activate        # Windows PowerShell
pip install -r requirements.txt

# Copy and fill in secrets
copy .env.example .env
# Edit .env — set GEMINI_API_KEY (required for P1/P2 AI features)
#              set RESEND_API_KEY (optional — email alerts)

# Seed the database (stores, recipes, 60 sample products)
python seed.py

# Start the server
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

API: [http://localhost:8000](http://localhost:8000)  
Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### 2 · Frontend (Next.js 14 PWA)

```bash
cd D:\Shop\frontend
npm install
npm run dev
```

App: [http://localhost:3000](http://localhost:3000)

---

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `GEMINI_API_KEY` | **P1/P2** | Fridge scanner, shelf-tag verifier, specials filter · [Get free key](https://aistudio.google.com/app/apikey) |
| `RESEND_API_KEY` | Optional | Real deal-alert emails · [resend.com](https://resend.com) free tier |
| `BREVO_API_KEY` | Optional | Brevo fallback email provider |
| `ALERT_EMAIL` | Optional | Recipient of automatic favorite-match alerts after each scrape (matches are still recorded without it) |
| `BACKEND_URL` | GitHub Secret | Public backend URL the daily workflow POSTs to (`/specials/scan`). Workflow warns and skips if unset |
| `NEXT_PUBLIC_API_URL` | Optional | Backend URL (default: `http://localhost:8000`) |

---

## Demo Script (Hackathon Pitch)

### Setup (30 s)
1. Start backend: `uvicorn main:app --reload`
2. Start frontend: `npm run dev`
3. Open [http://localhost:3000](http://localhost:3000) on mobile browser → **Add to Home Screen**

### Live Demo Flow

**1 · Household Profile** (top-right 👤)
- Enter suburb: `Kilbirnie`, city: `Wellington`
- Toggle **Loyalty Card Pricing** ON
- Select lifestyle tags: `👶 Kids` + `💪 Fitness`
- Slide meals/week to 5

**2 · Discover tab** 🍽️
- Type "quick dinner under $15" → AI returns ranked recipes
- Select **Butter Chicken** → see "1 ingredient on special today" badge
- Tap **+ Add ingredients to cart**

**3 · Deal Radar tab** ⚡
- Header button **⚡ Run Live Deal Scan** → scrape + Gemini filter
- Scroll deals — see `🧊 Buy 2 extra — locks in savings` on lamb chops
- Heart 🤍 two deals → switch to **❤️ My Watchlist**
- Tap **📬 Simulate Tomorrow's Deal Alert** → toast appears (email sent if key set)

**4 · Fridge & Cart tab** 🧊
- Sub-tab **📷 Fridge Scanner** → tap **Scan My Fridge** → take/upload a fridge photo
- Gemini detects items in ~1.5 s → editable chips appear with shelf-life colour dots
- Tap **🍳 What can I make now?** → see Zero-Spend / 1-Item Top-Up / Needs Shopping groups
- Switch to **🛒 Cart & Checklist**
- Tap **⚡ Compare Store Prices** → one-stop vs split-basket NZD + ☕ flat whites saved
- Tap **✏️** on any item → fix price manually or snap shelf tag for Gemini Vision verification

---

## Project Structure

```
D:\Shop\
├── frontend/           Next.js 14 App Router + Tailwind PWA
│   ├── app/
│   │   ├── discover/   Meal assistant + SpecialsGenerator
│   │   ├── fridge/     Camera scanner + Cart checklist
│   │   └── radar/      Deal radar + Favorites watchlist
│   └── components/
│       ├── discover/   ChatWidget, MenuCard, SpecialsGenerator
│       ├── fridge/     CameraCapture, FridgeResults, CartChecklist, PriceFixModal
│       ├── radar/      DealCard, FavoritesWatchlist
│       └── layout/     BottomNav, ProfileDrawer
├── backend/            Python FastAPI
│   ├── routers/        household, specials, recipes, fridge, cart, favorites, prices
│   ├── services/       gemini, scraper, optimizer, shelf_life, email_alert
│   ├── data/           kiwicart.db, seed_stores.json, seed_recipes.json
├── .github/
│   └── workflows/      daily_scrape.yml (06:00 NZST cron)
└── venv/               Python virtualenv
```

## Suburb & nearest stores

The suburb chip in the top bar searches `backend/data/nz_places.json` (fuzzy, so `kilbern` finds Kilbirnie).
Picking a suburb (`PUT /household/location`) switches to the nearest PAK'nSAVE, Woolworths and New World and reloads their prices.
Suburb data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), ODbL 1.0.

## Add to Home Screen (mobile PWA)

**iPhone Safari**: Open [http://localhost:3000](http://localhost:3000) → Share → **Add to Home Screen**  
**Android Chrome**: Open → ⋮ → **Add to Home Screen**

No App Store account required.

## Daily Specials Automation

The GitHub Actions workflow (`.github/workflows/daily_scrape.yml`) runs every day at 06:00 NZST.  
It calls `POST /specials/scan` which:
1. Pulls **real specials** from PAK'nSAVE Kilbirnie, Woolworths Kilbirnie and New World Newtown (`services/live_prices.py`, using the chains' own website APIs)
2. Deletes a store's sample (seed) products once its real data has arrived
3. Looks up the real price of every recipe ingredient at all 3 stores (recipe costs, recipe → cart, store comparison)
4. Matches `email_alert=1` favorites against specials, records them in `favorite_matches`, and emails `ALERT_EMAIL`

The same refresh also runs when the backend starts, if prices are not from today (`LIVE_PRICES=0` turns that off).
Only if every store is unreachable does it fall back to the seeded sample specials.
The chain APIs are unofficial and can change; a failing store keeps its last saved prices.

Trigger manually: **Actions → Daily Specials Scrape → Run workflow**
