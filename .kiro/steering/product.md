---
inclusion: always
---

# KiwiCart product rules

The rules the owner set while building KiwiCart with Kiro. Every change follows them.

## Prices
- Only three chains: PAK'nSAVE, Woolworths, New World.
- Every store keeps its own real price. Never assume one price for a whole chain
  (measured: Woolworths Wellington vs Christchurch differ on 152 of 284 items).
- Prices come from the chains' own websites, crawled into our own database.
  No third-party price data.
- Store a product once per chain group; store a price row per store.
- One picture per product, shared by every branch.
- Specials daily, every product twice a week.

## Area
- A household picks a suburb and a distance (default 5 km). Every store of the three chains
  in that distance is in its area; a chain with none that close gets its nearest store.
- The household can switch stores off; only the stores it uses show on any page.
- Show the branch name, address and distance wherever a price is shown.

## App
- The website UI is in English.
- No forced sign-in. A family shares one list with a 6-letter family code.
- Mobile first: one product per row on phones.
- Recipe cards show the whole-pack price to buy as the main price, never a per-serving price.
- Never show $0 for an ingredient: use the closest product and say "closest".

## Engineering
- Read the supermarket APIs gently: one page at a time per store, a few stores per chain at once,
  slow down on 429/403.
- Back up `backend/data/kiwicart.db` before any migration.
- Every API call is scoped to the caller's household (`services/tenant.py`).
