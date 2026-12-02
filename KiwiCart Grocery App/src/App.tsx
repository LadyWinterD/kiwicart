import { useState } from "react";
import foodGrid from "./assets/kiwicart-food-grid.png";

type IconName =
  | "sparkles"
  | "heart"
  | "clock"
  | "check"
  | "camera"
  | "search"
  | "fridge"
  | "radar"
  | "user"
  | "bell"
  | "edit"
  | "plus";

function Icon({ name, size = 18, filled = false }: { name: IconName; size?: number; filled?: boolean }) {
  const paths: Record<IconName, React.ReactNode> = {
    sparkles: <path d="m12 2 1.4 4.6L18 8l-4.6 1.4L12 14l-1.4-4.6L6 8l4.6-1.4L12 2ZM5 14l.8 2.2L8 17l-2.2.8L5 20l-.8-2.2L2 17l2.2-.8L5 14Zm13 1 .7 1.8 1.8.7-1.8.7L18 20l-.7-1.8-1.8-.7 1.8-.7L18 15Z" />,
    heart: <path d="M20.8 5.7a5.5 5.5 0 0 0-7.8 0L12 6.8l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 22l7.8-7.4 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z" />,
    clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
    check: <path d="m5 12 4 4L19 6" />,
    camera: <><path d="M4 7h3l1.5-2h7L17 7h3v12H4V7Z" /><circle cx="12" cy="13" r="3.5" /></>,
    search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
    fridge: <><rect x="6" y="2" width="12" height="20" rx="2" /><path d="M6 9h12M9 5v2m0 5v3" /></>,
    radar: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><path d="M12 12 18 6M12 3v2M3 12h2M12 19v2" /></>,
    user: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
    bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
    edit: <><path d="m4 16-1 5 5-1L19 9l-4-4L4 16Z" /><path d="m13 7 4 4" /></>,
    plus: <path d="M12 5v14M5 12h14" />,
  };

  return (
    <svg
      aria-hidden="true"
      className="icon"
      fill={filled ? "currentColor" : "none"}
      height={size}
      viewBox="0 0 24 24"
      width={size}
    >
      <g stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="2">
        {paths[name]}
      </g>
    </svg>
  );
}

function Photo({ slot, className = "" }: { slot: number; className?: string }) {
  const x = (slot % 3) * 50;
  const y = Math.floor(slot / 3) * 50;
  return (
    <div
      aria-hidden="true"
      className={`photo ${className}`}
      style={{ backgroundImage: `url(${foodGrid})`, backgroundPosition: `${x}% ${y}%` }}
    />
  );
}

function StoreBadge({ store }: { store: "PAK'nSAVE" | "Woolworths" | "New World" }) {
  return <span className={`store-badge store-${store.replace(/[^a-z]/gi, "").toLowerCase()}`}>{store}</span>;
}

function BottomNav({ active }: { active: "discover" | "cart" | "radar" }) {
  const items: { id: typeof active; label: string; icon: IconName }[] = [
    { id: "discover", label: "Discover", icon: "search" },
    { id: "cart", label: "Fridge & Cart", icon: "fridge" },
    { id: "radar", label: "Deal Radar", icon: "radar" },
  ];
  return (
    <nav className="bottom-nav" aria-label="Primary">
      {items.map((item) => (
        <button className={`nav-item ${active === item.id ? "active" : ""}`} key={item.id}>
          <span className="nav-icon"><Icon name={item.icon} size={20} /></span>
          {item.label}
        </button>
      ))}
    </nav>
  );
}

const recipes = [
  { title: "Teriyaki NZ Salmon Bowl", time: "20 mins", price: "$14.80", slot: 0 },
  { title: "15-Min Grass-Fed Beef Stir-Fry", time: "15 mins", price: "$12.40", slot: 1 },
  { title: "Creamy Mushroom Chicken", time: "25 mins", price: "$13.60", slot: 2 },
  { title: "Hidden Veggie Pasta", time: "20 mins", price: "$9.80", slot: 3 },
  { title: "Lemon Salmon & Greens", time: "22 mins", price: "$15.20", slot: 4 },
  { title: "Green Power Lunch Bowl", time: "12 mins", price: "$8.90", slot: 5 },
];

function RecipeCard({ item, defaultSelected = false }: { item: (typeof recipes)[number]; defaultSelected?: boolean }) {
  const [selected, setSelected] = useState(defaultSelected);
  const [liked, setLiked] = useState(false);
  return (
    <article className="recipe-card">
      <div className="recipe-photo-wrap">
        <Photo slot={item.slot} className="recipe-photo" />
        <span className="deal-count">2 specials</span>
        <button
          aria-label={`Favourite ${item.title}`}
          className={`heart-button ${liked ? "liked" : ""}`}
          onClick={() => setLiked(!liked)}
        >
          <Icon filled={liked} name="heart" size={15} />
        </button>
      </div>
      <div className="recipe-copy">
        <h3>{item.title}</h3>
        <div className="recipe-meta">
          <span><Icon name="clock" size={12} /> {item.time}</span>
          <strong>Est. {item.price}</strong>
        </div>
        <button className={`select-button ${selected ? "selected" : ""}`} onClick={() => setSelected(!selected)}>
          {selected ? <><Icon name="check" size={13} /> Selected</> : <><Icon name="plus" size={13} /> Select</>}
        </button>
      </div>
    </article>
  );
}

function DiscoverScreen() {
  const [added, setAdded] = useState(false);
  return (
    <section className="phone">
      <div className="statusbar"><span>9:41</span><span>● ● ▰</span></div>
      <main className="screen-content discover-content">
        <header className="home-header">
          <div>
            <p className="eyebrow">Kia ora!</p>
            <h1>Wellington Central</h1>
            <span className="rewards-pill">Clubcard & Everyday Rewards ON</span>
          </div>
          <button className="profile" aria-label="Household profile">
            <span className="profile-icons">👶 🐾 💪</span>
            <span className="profile-dot" />
          </button>
        </header>

        <div className="ai-search">
          <div className="ai-search-copy">
            <Icon name="sparkles" size={17} />
            <span>What are you craving today?</span>
            <small>e.g. Quick dinner under $15</small>
          </div>
          <button aria-label="Ask KiwiCart AI"><Icon name="sparkles" size={18} /></button>
        </div>

        <div className="filter-scroll" aria-label="Lifestyle filters">
          <button className="filter active">👶 Kids & Lunchbox</button>
          <button className="filter">🐾 Pets</button>
          <button className="filter">💪 High-Protein</button>
          <button className="filter">🌱 Plant-Based</button>
          <button className="filter">🛋️ Zero-Cook</button>
        </div>

        <article className="bundle-card">
          <div className="bundle-photos">
            {[0, 1, 3].map((slot) => <Photo className="bundle-thumb" key={slot} slot={slot} />)}
          </div>
          <div className="bundle-copy">
            <span>Today’s smart bundle</span>
            <h2>3 meals for est. $28.50</h2>
            <p>Save $14.20 across your basket</p>
          </div>
          <button className={added ? "added" : ""} onClick={() => setAdded(!added)}>
            {added ? "Added ✓" : "Add all"}
          </button>
        </article>

        <div className="section-heading">
          <div><span>Made for your household</span><h2>Tonight’s best-value picks</h2></div>
          <button>See all</button>
        </div>
        <div className="recipe-grid">
          {recipes.map((item, index) => <RecipeCard defaultSelected={index === 0} item={item} key={item.title} />)}
        </div>
      </main>
      <BottomNav active="discover" />
    </section>
  );
}

const checklist = [
  { section: "PRODUCE", name: "Fresh Baby Spinach 120g", unit: "$1.66 / 100g", store: "Woolworths" as const, slot: 5 },
  { section: "PRODUCE", name: "Sweet Red Onions 500g", unit: "$0.68 / 100g", store: "New World" as const, slot: 3 },
  { section: "MEAT & SEAFOOD", name: "NZ King Salmon Fillets 400g", unit: "$2.49 / 100g", store: "PAK'nSAVE" as const, slot: 4 },
  { section: "MEAT & SEAFOOD", name: "Grass-Fed Ribeye Steak 500g", unit: "$2.30 / 100g", store: "PAK'nSAVE" as const, slot: 7 },
  { section: "PET & PANTRY", name: "Purina Fancy Feast Cat Food 12pk", unit: "$1.18 / can", store: "New World" as const, slot: 6 },
  { section: "PET & PANTRY", name: "Fresh NZ Strawberries 250g", unit: "$1.20 / 100g", store: "Woolworths" as const, slot: 8 },
];

function ChecklistRow({ item }: { item: (typeof checklist)[number] }) {
  const [checked, setChecked] = useState(false);
  return (
    <div className={`check-row ${checked ? "checked" : ""}`}>
      <button aria-label={`Check off ${item.name}`} className="checkbox" onClick={() => setChecked(!checked)}>
        {checked && <Icon name="check" size={13} />}
      </button>
      <Photo className="product-thumb" slot={item.slot} />
      <div className="product-info">
        <h3>{item.name}</h3>
        <div className="product-price"><strong>{item.unit}</strong><StoreBadge store={item.store} /></div>
        <span className="verified">Verified by neighbour <Icon name="check" size={9} /></span>
      </div>
      <button className="fix-button"><Icon name="edit" size={12} /> Fix</button>
    </div>
  );
}

function CartScreen() {
  return (
    <section className="phone">
      <div className="statusbar"><span>9:41</span><span>● ● ▰</span></div>
      <main className="screen-content cart-content">
        <header className="page-header">
          <div><p className="eyebrow">Your smart kitchen</p><h1>Fridge & Cart</h1></div>
          <button className="round-button" aria-label="Notifications"><Icon name="bell" size={19} /><span /></button>
        </header>

        <article className="scanner-card">
          <div className="scanner-top">
            <div><span className="scanner-label"><Icon name="sparkles" size={13} /> Vision AI</span><h2>Shop what you need.<br />Use what you have.</h2></div>
            <button><Icon name="camera" size={19} /> Snap your fridge</button>
          </div>
          <p>Auto-deduct existing items & match zero-spend recipes</p>
          <div className="detected-items">
            <span><Photo slot={8} />Free-Range Eggs</span>
            <span><Photo slot={5} />Broccoli <em>2d</em></span>
            <span><Photo slot={3} />Red Onion</span>
            <span><Photo slot={2} />Oat Milk</span>
          </div>
        </article>

        <article className="comparison-card">
          <div className="comparison-title"><div><span>SMART PRICE COMPARISON</span><h2>Your 7-item basket</h2></div><span className="live-dot">Live prices</span></div>
          <div className="compare-options">
            <button>
              <span>One-stop cheapest</span>
              <strong>$34.20</strong>
              <small>PAK’nSAVE Kilbirnie</small>
            </button>
            <button className="optimal">
              <span>Optimal split basket <Icon name="check" size={12} /></span>
              <strong>$29.40</strong>
              <small>Save $4.80 · ~1 flat white</small>
            </button>
          </div>
          <div className="store-split">
            <StoreBadge store="PAK'nSAVE" /><span>4 items</span>
            <StoreBadge store="Woolworths" /><span>2 items</span>
            <StoreBadge store="New World" /><span>1 item</span>
          </div>
        </article>

        <div className="section-heading checklist-heading">
          <div><span>OPTIMAL IN-STORE ROUTE</span><h2>Shopping checklist</h2></div>
          <b>0 / 7</b>
        </div>
        <div className="checklist">
          {checklist.map((item) => (
            <div key={item.name}>
              <p className="check-section">{item.section}</p>
              <ChecklistRow item={item} />
            </div>
          ))}
        </div>
      </main>
      <BottomNav active="cart" />
    </section>
  );
}

function DealCard({
  title, price, oldPrice, discount, store, slot, badge, badgeType,
}: {
  title: string; price: string; oldPrice?: string; discount: string;
  store: "PAK'nSAVE" | "Woolworths" | "New World"; slot: number; badge: string; badgeType: "freeze" | "caution";
}) {
  const [liked, setLiked] = useState(store === "PAK'nSAVE");
  return (
    <article className="deal-card">
      <div className="deal-image">
        <Photo slot={slot} />
        <span className="discount">{discount}</span>
        <button aria-label={`Favourite ${title}`} className={liked ? "liked" : ""} onClick={() => setLiked(!liked)}>
          <Icon filled={liked} name="heart" size={16} />
        </button>
      </div>
      <div className="deal-body">
        <StoreBadge store={store} />
        <h3>{title}</h3>
        <div className="deal-price"><strong>{price}</strong>{oldPrice && <s>{oldPrice}</s>}</div>
        <p className={`stock-badge ${badgeType}`}>{badge}</p>
      </div>
    </article>
  );
}

function RadarScreen() {
  const [scanning, setScanning] = useState(false);
  const [alert, setAlert] = useState(false);
  return (
    <section className="phone">
      <div className="statusbar"><span>9:41</span><span>● ● ▰</span></div>
      <main className="screen-content radar-content">
        <header className="radar-header">
          <div><p className="eyebrow">Wellington · updated 4m ago</p><h1>Daily Deal Radar</h1></div>
          <button className="radar-round"><Icon name="radar" size={20} /></button>
        </header>
        <div className="scan-actions">
          <button className="scan-button" onClick={() => { setScanning(true); setTimeout(() => setScanning(false), 1000); }}>
            <Icon name="sparkles" size={16} />{scanning ? "Scanning 3 stores…" : "Run live deal scan"}
          </button>
          <button className="simulate-button" onClick={() => setAlert(!alert)}>{alert ? "Alert active ✓" : "Simulate alert"}</button>
        </div>

        <article className={`watch-alert ${alert ? "pulse" : ""}`}>
          <Photo className="alert-photo" slot={4} />
          <div><span>WATCHLIST MATCH · 38% DROP</span><h2>NZ King Salmon is now $24.99/kg</h2><p>PAK’nSAVE Kilbirnie · Best in 8 weeks</p></div>
          <Icon name="bell" size={18} />
        </article>

        <div className="section-heading radar-heading">
          <div><span>BEST MATCHES FOR YOU</span><h2>Stock up smarter</h2></div>
          <span className="match-count">12 deals</span>
        </div>

        <div className="deal-grid">
          <DealCard
            badge="🧊 Freezable · Buy 2 extra"
            badgeType="freeze"
            discount="-39%"
            oldPrice="$18.99"
            price="$11.50"
            slot={7}
            store="PAK'nSAVE"
            title="Grass-Fed Ribeye Steak 500g"
          />
          <DealCard
            badge="⚠ 2-day life · Buy 1 only"
            badgeType="caution"
            discount="-40%"
            oldPrice="$4.99"
            price="$2.99"
            slot={8}
            store="Woolworths"
            title="Fresh NZ Strawberries 250g"
          />
        </div>

        <article className="wide-deal">
          <Photo className="wide-photo" slot={6} />
          <div className="wide-copy">
            <div><StoreBadge store="New World" /><span className="discount">-26%</span></div>
            <h3>Fancy Feast Cat Food 12pk</h3>
            <p><strong>$14.20</strong> <s>$19.20</s></p>
            <span className="pet-match">🐾 Pet watchlist match · 4 weeks left</span>
          </div>
          <button className="heart-button liked" aria-label="Favourite cat food"><Icon filled name="heart" size={16} /></button>
        </article>

        <div className="radar-insight">
          <span><Icon name="sparkles" size={15} /></span>
          <div><strong>KiwiCart tip</strong><p>Your freezer has room for 4 extra meals — the ribeye is your best stock-up.</p></div>
        </div>
      </main>
      <BottomNav active="radar" />
    </section>
  );
}

type PageName = "discover" | "cart" | "radar";

function DesktopNav({ active }: { active: PageName }) {
  const links: { id: PageName; label: string }[] = [
    { id: "discover", label: "Discover" },
    { id: "cart", label: "Fridge & Cart" },
    { id: "radar", label: "Deal Radar" },
  ];
  return (
    <nav className="desktop-nav">
      <div className="desktop-nav-inner">
        <div className="desktop-logo"><span>K</span><div><strong>KiwiCart AI</strong><small>Shop fresh. Spend less.</small></div></div>
        <div className="desktop-links">
          {links.map((link) => <button className={active === link.id ? "active" : ""} key={link.id}>{link.label}</button>)}
        </div>
        <div className="desktop-account">
          <button className="location-pill">Wellington Central <span>· Clubcard ON</span></button>
          <button className="household-avatar" aria-label="Household profile"><span>Kids</span><span>Pets</span><span>Fitness</span></button>
        </div>
      </div>
    </nav>
  );
}

function DesktopBundle() {
  return (
    <aside className="desktop-basket">
      <div className="desktop-bundle">
        <div className="desktop-bundle-top">
          <div className="bundle-photos">
            {[0, 1, 3].map((slot) => <Photo className="bundle-thumb" key={slot} slot={slot} />)}
          </div>
          <span>WEEKLY SMART BUNDLE</span>
        </div>
        <h2>Today’s 3-Meal<br />Specials Bundle</h2>
        <div className="bundle-total"><strong>$28.50</strong><span>Save $14.20</span></div>
        <button className="desktop-add"><Icon name="plus" size={16} /> Add all 3 meals</button>
      </div>
      <div className="ingredients-card">
        <div className="ingredients-head"><div><span>LIVE MERGED BASKET</span><h3>12 ingredients</h3></div><b>3 meals</b></div>
        {[
          ["NZ salmon fillets", "400g", 4],
          ["Grass-fed beef strips", "500g", 7],
          ["Fresh seasonal greens", "3 items", 5],
          ["Pantry essentials", "5 items", 6],
        ].map(([name, quantity, slot]) => (
          <div className="ingredient-line" key={String(name)}>
            <Photo slot={Number(slot)} />
            <span>{name}<small>{quantity}</small></span>
            <Icon name="check" size={15} />
          </div>
        ))}
        <div className="basket-saving"><span>Estimated basket</span><strong>$28.50</strong><small>You’re saving $14.20 today</small></div>
        <button className="compare-cta">Compare 3 supermarkets <span>→</span></button>
        <p className="basket-note">Live prices from stores within 8 km</p>
      </div>
    </aside>
  );
}

function DesktopDiscover() {
  return (
    <section className="desktop-frame">
      <DesktopNav active="discover" />
      <main className="desktop-main desktop-discover">
        <div className="planner-hero">
          <span className="desktop-kicker"><Icon name="sparkles" size={15} /> YOUR AI MEAL PLANNER</span>
          <h1>Kia ora! What are you craving this week?</h1>
          <p>Tell us what sounds good and we’ll optimise recipes against live local specials.</p>
          <div className="desktop-search"><Icon name="sparkles" size={20} /><span>e.g. 3 quick family dinners under $45</span><button><Icon name="sparkles" size={18} /> Plan my week</button></div>
          <div className="desktop-filters">
            <button className="active">Kids & Lunchbox</button><button>Pets</button><button>High-Protein</button><button>Plant-Based</button><button>Zero-Cook</button>
          </div>
        </div>
        <div className="desktop-layout discover-layout">
          <section className="desktop-recipes">
            <div className="desktop-section-head"><div><span>CURATED FOR YOUR HOUSEHOLD</span><h2>Best-value picks this week</h2></div><button>View all 24 recipes →</button></div>
            <div className="desktop-recipe-grid">
              {recipes.map((item, index) => <RecipeCard defaultSelected={index === 0 || index === 3} item={item} key={item.title} />)}
            </div>
          </section>
          <DesktopBundle />
        </div>
      </main>
    </section>
  );
}

function DesktopScanner() {
  return (
    <article className="desktop-scanner">
      <span className="scanner-label"><Icon name="sparkles" size={14} /> KIWI VISION AI</span>
      <h1>Scan or Upload<br />Your Fridge Photo</h1>
      <p>We’ll detect what you have, check shelf life and remove it from your shopping list automatically.</p>
      <button><Icon name="camera" size={21} /> Choose a fridge photo</button>
      <div className="desktop-detected">
        <strong>4 items detected</strong>
        {[
          ["Free-Range Eggs", 8, "Fresh"],
          ["Broccoli", 5, "2d left"],
          ["Red Onion", 3, "Fresh"],
          ["Oat Milk", 2, "5d left"],
        ].map(([name, slot, life]) => (
          <div key={String(name)}><Photo slot={Number(slot)} /><span>{name}<small>{life}</small></span><i className={life === "2d left" ? "warn" : ""} /></div>
        ))}
      </div>
    </article>
  );
}

function DesktopComparison() {
  return (
    <article className="desktop-comparison">
      <div className="desktop-section-head"><div><span>SMART PRICE COMPARISON</span><h2>Your 7-item basket</h2></div><b>Live now</b></div>
      <div className="desktop-compare-option">
        <div><span>ONE-STOP CHEAPEST</span><h3>PAK’nSAVE Kilbirnie</h3><small>All 7 items · 3.1 km away</small></div><strong>$34.20</strong>
      </div>
      <div className="desktop-compare-option optimal">
        <div><span><Icon name="sparkles" size={13} /> OPTIMAL SPLIT BASKET</span><h3>Best price across 3 stores</h3><small>Save $4.80 · about 1 flat white</small></div><strong>$29.40</strong>
      </div>
      <div className="desktop-store-split">
        <div><StoreBadge store="PAK'nSAVE" /><span>4 items</span><strong>$16.80</strong></div>
        <div><StoreBadge store="Woolworths" /><span>2 items</span><strong>$8.10</strong></div>
        <div><StoreBadge store="New World" /><span>1 item</span><strong>$4.50</strong></div>
      </div>
      <button className="compare-cta">Use optimal split basket <span>→</span></button>
    </article>
  );
}

function DesktopCart() {
  const groups = ["PRODUCE", "MEAT & SEAFOOD", "PET & PANTRY"];
  return (
    <section className="desktop-frame">
      <DesktopNav active="cart" />
      <main className="desktop-main cart-workspace">
        <div className="workspace-head"><div><span className="desktop-kicker">SMART KITCHEN WORKSPACE</span><h1>Fridge & Cart</h1><p>Build the lowest-cost basket from what’s already in your kitchen.</p></div><div className="sync-pill"><i /> Prices synced 4 min ago</div></div>
        <div className="desktop-layout cart-layout">
          <section className="cart-left"><DesktopScanner /><DesktopComparison /></section>
          <section className="desktop-checklist">
            <div className="checklist-top"><div><span>OPTIMAL IN-STORE ROUTE</span><h2>Shopping checklist</h2><p>Grouped by aisle and cheapest store</p></div><div><strong>0 / 7</strong><span>items collected</span></div></div>
            {groups.map((group) => (
              <div className="desktop-check-group" key={group}>
                <div className="group-label"><span>{group}</span><b>{checklist.filter((item) => item.section === group).length} items</b></div>
                {checklist.filter((item) => item.section === group).map((item) => <ChecklistRow item={item} key={item.name} />)}
              </div>
            ))}
          </section>
        </div>
      </main>
    </section>
  );
}

const desktopDeals = [
  { title: "Grass-Fed Ribeye Steak 500g", price: "$11.50", oldPrice: "$18.99", discount: "-39%", store: "PAK'nSAVE" as const, slot: 7, badge: "🧊 Freezable · Buy 2 extra", badgeType: "freeze" as const },
  { title: "Fresh NZ Strawberries 250g", price: "$2.99", oldPrice: "$4.99", discount: "-40%", store: "Woolworths" as const, slot: 8, badge: "⚠ 2-day shelf life · Buy 1 only", badgeType: "caution" as const },
  { title: "Fancy Feast Cat Food 12pk", price: "$14.20", oldPrice: "$19.20", discount: "-26%", store: "New World" as const, slot: 6, badge: "🐾 Pet Watchlist · Stock up +2", badgeType: "freeze" as const },
  { title: "NZ King Salmon Fillets 400g", price: "$9.99", oldPrice: "$15.99", discount: "-38%", store: "PAK'nSAVE" as const, slot: 4, badge: "🧊 Freezable · Best in 8 weeks", badgeType: "freeze" as const },
];

function DesktopRadar() {
  const [filter, setFilter] = useState("All Stores");
  const [scanning, setScanning] = useState(false);
  return (
    <section className="desktop-frame">
      <DesktopNav active="radar" />
      <main className="desktop-main desktop-radar">
        <div className="radar-actionbar">
          <div><span className="desktop-kicker">UPDATED 4 MINUTES AGO</span><h1>Daily Supermarket Deal Radar</h1><p>Live specials matched to your household, watchlist and shelf-life preferences.</p></div>
          <div className="desktop-radar-actions"><button className="desktop-simulate"><Icon name="bell" size={17} /> Simulate deal alert</button><button className="desktop-scan" onClick={() => { setScanning(true); setTimeout(() => setScanning(false), 1000); }}><Icon name="sparkles" size={17} /> {scanning ? "Scanning stores…" : "Run live deal scan"}</button></div>
        </div>
        <div className="desktop-store-filters">
          {["All Stores", "PAK'nSAVE", "Woolworths", "New World"].map((store) => <button className={filter === store ? "active" : ""} key={store} onClick={() => setFilter(store)}>{store}</button>)}
        </div>
        <article className="desktop-alert">
          <Photo slot={4} /><div><span>WATCHLIST MATCH · 38% PRICE DROP</span><h2>NZ King Salmon Fillets dropped to $24.99/kg at PAK’nSAVE</h2><p>Lowest price in 8 weeks · Kilbirnie store · 3.1 km away</p></div><button>View deal <span>→</span></button>
        </article>
        <div className="desktop-deals-head"><div><span>BEST MATCHES FOR YOUR HOUSEHOLD</span><h2>Weekly specials worth your trolley</h2></div><div><b>12 deals</b><span>Potential savings $46.80</span></div></div>
        <div className="desktop-deal-grid">
          {desktopDeals.map((deal) => <DealCard {...deal} key={deal.title} />)}
        </div>
        <div className="desktop-tip"><span><Icon name="sparkles" size={19} /></span><div><strong>Smart stock-up insight</strong><p>Your freezer has room for 4 extra meals. The ribeye and salmon are your strongest price-history buys today.</p></div><button>Review freezer plan →</button></div>
      </main>
    </section>
  );
}

export default function App() {
  return (
    <div className="app-shell">
      <div className="showcase-title">
        <span className="brand-mark">K</span>
        <div><strong>KiwiCart AI · Responsive Product Suite</strong><span>Desktop web and mobile PWA views</span></div>
      </div>
      <div className="format-label"><span>DESKTOP WEB</span><b>1440 × 900</b></div>
      <div className="desktops">
        <DesktopDiscover />
        <DesktopCart />
        <DesktopRadar />
      </div>
      <div className="format-label mobile-label"><span>MOBILE PWA</span><b>iPhone 15 Pro · 393 × 852</b></div>
      <div className="phones">
        <DiscoverScreen />
        <CartScreen />
        <RadarScreen />
      </div>
    </div>
  );
}
