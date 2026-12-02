# Project: KiwiCart AI — Smart NZ Grocery Deal Radar & Fridge-to-Cart Optimizer

## 1. Product Vision & Architecture
A mobile-first Responsive Web App (PWA) for New Zealand households (supporting PAK'nSAVE, Woolworths, and New World) that eliminates grocery overspending and food waste. By combining an automated daily weekly-specials radar, Vision AI fridge scanning, customizable household profiles (kids, pets, fitness, plant-based, zero-cook), and shelf-life stock-up calculations, it tells users exactly what to cook, what to buy, and which local store offers the lowest total price.

* **Platform**: Single-codebase Responsive Web + PWA (Next.js / React + Tailwind CSS) for instant desktop planning and borderless mobile Safari "Add to Home Screen" in-store use (no Apple Developer account required).
* **Backend & AI Stack**: Python FastAPI + SQLite; **Google Gemini API (Free Tier)** for multimodal fridge scanning, shelf-tag price verification, and recipe matching; **GitHub Actions Cron** for daily specials ingestion.

---

## 2. User Onboarding & Household Profile
Users complete a 10-second setup upon first launch (editable anytime via top-right profile drawer):
1. **Location & Loyalty Cards**: Enter NZ suburb/city (e.g., Wellington Central, Auckland CBD) to match the nearest PAK'nSAVE, Woolworths, and New World stores. Toggle switch for `Clubcard & Everyday Rewards` pricing (default: ON).
2. **Household Lifestyle Tags (Multi-Select Bubbles)**:
   * `👶 Kids & School Lunchbox`: Prioritizes kid-friendly meals and weekly specials on lunchbox staples (berries, yogurt pouches, cheese sticks, crackers).
   * `🐾 Pet Corner (Cat/Dog)`: Adds pet food, treats, and litter specials into the unified supermarket comparison.
   * `💪 Fitness & High-Protein`: Ranks meat, seafood, eggs, and dairy specials by lowest cost per 100g of protein.
   * `🌱 Plant-Based / Veggie`: Highlights seasonal produce and plant-protein markdowns.
   * `🛋️ Zero-Cook / Ready-to-Eat`: Curates deli rotisserie chickens, ready-made salads, and no-cook meal deals for busy days.
3. **Weekly Cooking Frequency Slider**: Sets how many meals are cooked at home per week and serving size (e.g., 4 meals/week, 2 people) to power shelf-life stock-up logic.

---

## 3. Core Functional Requirements

### FR-1: Conversational Meal Assistant & Bidirectional Menu Engine (Home)
* **Interactive AI Chat Widget**: Greets the user ("What are you craving today?") with natural language input (e.g., *"Quick dinner under $15"*) and one-tap lifestyle filter pills.
* **Curated Signature Menu Cards**: Displays 6-8 pre-loaded popular recipes with estimated basket cost and prep time; supports single or multi-select with automatic ingredient merging.
* **Today's Specials Menu Generator**: Automatically builds cost-optimized meal ideas based on that day's steepest supermarket markdowns.

### FR-2: Vision AI Fridge Scanner & Bidirectional Inventory Matching
* **One-Tap Mobile Camera Capture**: Uses HTML5 `capture="environment"` with client-side image compression (<200KB) for ~1.5s Gemini Vision inference.
* **Forward Mode (Recipe Deduction)**: Subtracts detected fridge items and staple condiments (e.g., soy sauce, butter, half an onion) from selected recipes so users only buy what is missing.
* **Reverse Mode ("What Can I Make Now?")**: When users don't know what to eat, scans the fridge and groups recipe matches into:
  * **Zero-Spend Cook Now (100% Match)**: Recipes ready using only existing fridge inventory.
  * **1-Item Special Top-Up (80%+ Match)**: Recipes missing just 1-2 ingredients that happen to be on special nearby.
* **Eat-First Ordering**: Orders multi-meal plans so short-shelf-life items (fresh fish, leafy greens) are cooked earlier in the week than hardy/frozen items.

### FR-3: Automated Daily Specials Radar & Favorite Deal Alerts
* **Daily Full-Specials Scraper**: Scheduled script (GitHub Actions Cron) fetches full `Weekly Specials` category feeds from local PAK'nSAVE, Woolworths, and New World endpoints (not keyword-limited), using Gemini AI to filter out pseudo-discounts and tag items by dietary/household category.
* **Live Demo Trigger**: Includes an `"⚡ Run Live Deal Scan"` button in the UI header to trigger real-time fetching and AI filtering on demand during live demos.
* **Favorites Deal Watchlist & Notifications**: Users heart favorite dishes (tracking total ingredient basket cost) or specific items (e.g., salmon, avocados, pet food, kids' yogurt). Matching daily specials trigger an automated email alert (via Resend/Brevo free tier) and an in-app Daily Deal Digest banner.

### FR-4: Multi-Store Price Optimizer, Shelf-Life Stock-Up & Crowdsourced Price Fix
* **One-Stop vs. Split-Basket Comparison**: Calculates both the cheapest single supermarket for the entire list and the optimal multi-store split using normalized **Unit Prices ($/100g or $/100ml)**.
* **Frequency-Aware Shelf-Life Stock-Up Advice**:
  * *Freezable / Long-Shelf-Life Specials* (e.g., half-price steak, canned goods, cat food): Recommends buying 2-3 extra units based on weekly cooking frequency to lock in savings without spoilage.
  * *Perishable Specials* (e.g., 2-day shelf-life berries or baby spinach): Explicitly advises buying only 1 pack to prevent food waste.
* **In-Store Aisle Checklist & Live Savings Tracker**: Groups shopping items by supermarket aisle (Produce, Meat, Chilled, Pet, Pantry) with tap-to-check progress and a live savings counter (in NZD and equivalent Flat Whites).
* **Crowdsourced Price Correction & AI Shelf-Tag Verification**: Any item row features a `"✏️ Fix Price"` action allowing in-store users to submit a lower shelf price manually (with sanity-check guardrails) or snap a photo of the yellow shelf tag for instant Gemini Vision verification, updating the local price with a `"Verified by neighbor"` timestamp.

---

## 4. Hackathon MVP Execution Priorities

| Priority | Milestone | Deliverable | Scope Guardrail |
| :--- | :--- | :--- | :--- |
| **P0** | **Core Skeleton** | Responsive PWA shell (3 bottom tabs: Discover, Fridge & Cart, Deal Radar) + Household Profile + SQLite local store price DB + One-Stop vs. Split comparison | Pre-seed 3 representative stores in one NZ city (e.g., Wellington or Auckland) for instant 50ms responses, with live API fallback. |
| **P1** | **Gemini Vision & AI** | Compressed mobile camera upload -> Gemini Vision fridge scanner (forward deduction & reverse recipe match) + AI shelf-tag price verifier | Use Google AI Studio free tier `gemini-2.5-flash` with strict JSON schema output. |
| **P2** | **Deal Radar & Alerts** | Live Weekly Specials scraper + Favorites Watchlist + Resend email alert & in-app daily digest + Shelf-life stock-up tips | Include a one-click `"Simulate Tomorrow's Deal Alert"` button for reliable live pitch demos. |
