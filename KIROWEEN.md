# KiwiCart — Kiroween 2026 submission

**Category:** Frankenstein 🧟
**Tagline:** 388 supermarkets, two rival websites, one shopping list.
**Repo:** [github.com/LadyWinterD/kiwicart](https://github.com/LadyWinterD/kiwicart) (MIT)
**Live:** [power-e.tail39a954.ts.net:8443](https://power-e.tail39a954.ts.net:8443)

---

## Inspiration

In New Zealand, two companies run almost every supermarket. Their prices are not the same
from store to store: we measured 152 of 284 Woolworths products priced differently in
Wellington and Christchurch. The two groups' websites don't talk to each other, and
checking three apps before every shop is tiring. So we stitched them together.

## What it does

KiwiCart shows, for anything you search or any special this week, the price at **every**
PAK'nSAVE, Woolworths and New World within a distance you choose (default 5 km): each
store's own price, branch name, address and distance, cheapest first.

- **Home:** search and 9 categories; one row per product on a phone; "Compare 9 stores ›".
- **Shopping list:** shared by a family with a 6-letter code, no sign-in. Buy it all at one
  store or the cheapest mix. A finished list folds into a dated trip you can buy again.
- **Recipes:** 100 recipes priced at your stores, with an "only dishes with special prices" switch.
- **Favourites:** what you buy often, with today's price at each store.
- **My household:** suburb, distance, and which of the nearby stores you actually go to.

## Why it's a Frankenstein

It sews together parts that were never meant to meet:

| Body part | Where it comes from |
|---|---|
| Foodstuffs API (PAK'nSAVE + New World) | One product list, a price per store |
| Woolworths API | A different product list, a different session model |
| The stitching | Matching the same product across the two lists (brand + name words + size), in memory, ~1 ms per product |
| Brain | A local price database: 388 stores, ~68,000 products, ~5.3 million store prices |
| Map | OpenStreetMap suburbs for distance; Woolworths' own regions to fix stores placed by name (its "Mt Wellington" is in Auckland) |
| Cookbook | TheMealDB + USDA MyPlate recipes, tidied once by Gemini |
| Heart | FastAPI + Next.js PWA |
| Way out of the lab | Tailscale Funnel, serving a PC at home over HTTPS |

## How we built it with Kiro

KiwiCart started on 20 November 2026 as a Kiro spec, and most of the app was then built
with **Kiro Crew** (the Kiro agent) from 1 December.

1. **Spec first.** The project began as requirements, design and a task list
   (`.kiro/specs/kiwicart/`). The agent finished those tasks, then kept building as the
   product grew past the first spec.
2. **Steering from the owner's rules.** Every rule the owner gave ("each store keeps its own
   real price", "English UI", "no forced login", "recipe cards show the whole-pack price")
   was kept and applied to later changes. They are written down in `.kiro/steering/product.md`.
   Kiro's memory kept them across many sessions and context resets.
3. **Mockups before code.** For each UI change the agent drew 2–3 options inline in the chat,
   the owner picked one (for example "A + X" for the price list and filters), and the agent built it.
4. **Measure, then change.** Before speeding up the crawler, the agent tested the largest page
   each site accepts (50 and 120 items), then sped it up ~4× with a back-off that slows on 429/403.
   When pages slowed to 5 s with more stores, it profiled the query and replaced a 130 ms name
   scan with an in-memory word index (24 cards: 3.2 s → 0.04 s).
5. **Safe data work.** Before every migration the agent backed up the database, and each data
   change was checked on a throw-away household before touching the owner's.
6. **MCP.** A Figma MCP server (`.kiro/settings/mcp.json`) was set up for the design import.

## Challenges

- The two groups list the same product differently ("Anchor Blue Milk 2L" vs "Anchor Milk Standard Blue 2l").
- Crawling 388 stores politely from one home PC: about 29 stores an hour at first, about 128 after the speed-up.
- One card per product, not one per store: the same special at 5 New Worlds was showing 5 times.
- Deciding what "special" means when the cheapest store isn't the one with the deal.

## What's next

- Stock status (Woolworths reports in stock / out of stock per store).
- Store identical prices once per chain (73% of store prices equal the chain's common price),
  then move the database to the cloud.

## Demo video (about 3 minutes)

| Time | Show |
|---|---|
| 0:00 | Problem: same milk, different price at every store; three apps to check. |
| 0:20 | Home on a phone: search "milk", one row per product, "Compare 9 stores" with addresses. |
| 0:50 | Change suburb to Ponsonby (Auckland): new stores in 0.2 s, prices follow. |
| 1:10 | My household: distance 5 → 10 km, untick a store, the list follows. |
| 1:30 | Recipes: "only dishes with special prices", add ingredients to the list. |
| 1:55 | Shopping list: one store vs cheapest mix, tick all, it folds into a trip, "buy again". |
| 2:20 | Under the hood: the database (388 stores), the crawler log, the `.kiro` specs and steering. |
| 2:45 | Built with Kiro Crew: mockups in chat, rules kept as steering. |
