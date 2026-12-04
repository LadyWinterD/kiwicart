// Browser calls go through the Next.js "/backend" rewrite (see next.config.mjs),
// so the app also works when opened from another device (e.g. a phone).
import { getMember } from "@/lib/member";

const BASE = process.env.NEXT_PUBLIC_API_URL ?? "/backend";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const member = getMember();
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      // so the list can show who added what
      ...(member ? { "X-Family-Code": member.code } : {}),
      ...(member?.name ? { "X-Member": encodeURIComponent(member.name) } : {}),
      ...init?.headers,
    },
  });
  // The saved code stopped working (someone made a new one): join again, or start fresh
  if (res.status === 401 && member && typeof window !== "undefined" && !window.location.pathname.startsWith("/join")) {
    window.location.href = "/join?changed=1";
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${path} → ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Household
  getHousehold: () => request("/household"),
  getAreaStores: () => request("/household/area-stores"),
  putPickedStores: (store_ids: number[]) =>
    request("/household/stores", { method: "PUT", body: JSON.stringify({ store_ids }) }),
  putRadius: (radius_km: number) =>
    request("/household/radius", { method: "PUT", body: JSON.stringify({ radius_km }) }),
  putHousehold: (body: unknown) =>
    request("/household", { method: "PUT", body: JSON.stringify(body) }),

  // Recipes
  getRecipes: (tags?: string[]) => {
    const qs = tags?.length ? `?tags=${tags.join(",")}` : "";
    return request(`/recipes${qs}`);
  },
  postRecipesMenu: (body: unknown) =>
    request("/recipes/menu", { method: "POST", body: JSON.stringify(body) }),
  postRecipesMatch: (body: unknown) =>
    request("/recipes/match", { method: "POST", body: JSON.stringify(body) }),

  // Fridge
  postFridgeScan: (body: unknown) =>
    request("/fridge/scan", { method: "POST", body: JSON.stringify(body) }),

  // Cart
  getCart: () => request("/cart"),
  postCartAdd: (body: unknown) =>
    request("/cart/add", { method: "POST", body: JSON.stringify(body) }),
  postCartAddItems: (items: { name: string; quantity: string }[]) =>
    request("/cart/add-items", { method: "POST", body: JSON.stringify({ items }) }),
  deleteCartItem: (id: number) =>
    request(`/cart/${id}`, { method: "DELETE" }),
  patchCartCheck: (id: number) =>
    request(`/cart/${id}/check`, { method: "PATCH" }),
  postCartOptimize: () =>
    request("/cart/optimize", { method: "POST" }),
  // Recipe ideas + editable fridge list
  postRecipeIdeas: (body: unknown) =>
    request("/recipes/ideas", { method: "POST", body: JSON.stringify(body) }),
  postRecipeLibrary: (body: unknown) =>
    request("/recipes/library", { method: "POST", body: JSON.stringify(body) }),
  postRecipeImages: (recipes: unknown[]) =>
    request("/recipes/images", { method: "POST", body: JSON.stringify({ recipes }) }),
  getFridgeItems: () => request("/fridge/items"),
  putFridgeItems: (items: { name: string; quantity?: string; shelf_life_days?: number }[]) =>
    request("/fridge/items", { method: "PUT", body: JSON.stringify({ items }) }),
  patchCartQuantity: (itemId: number, quantity: number) =>
    request(`/cart/${itemId}/quantity`, { method: "PATCH", body: JSON.stringify({ quantity }) }),
  postCartMoveLine: (itemId: number, storeId: number) =>
    request(`/cart/${itemId}/store`, { method: "POST", body: JSON.stringify({ store_id: storeId }) }),
  postCartApply: (strategy: "one_stop" | "split" | "store", store_id?: number) =>
    request("/cart/apply", { method: "POST", body: JSON.stringify({ strategy, store_id }) }),

  // Specials
  getSpecials: () => request("/specials"),
  postSpecialsScan: () =>
    request("/specials/scan", { method: "POST" }),
  getSpecialsDigest: () => request("/specials/digest"),

  // Favorites
  getFavorites: () => request("/favorites"),
  postFavorite: (body: unknown) =>
    request("/favorites", { method: "POST", body: JSON.stringify(body) }),
  deleteFavorite: (id: number) =>
    request(`/favorites/${id}`, { method: "DELETE" }),
  simulateAlert: () =>
    request("/favorites/alert/simulate", { method: "POST" }),

  // Location, stores, home page
  getPlaces: (q: string) => request(`/places?q=${encodeURIComponent(q)}`),
  getStores: () => request("/stores"),
  putLocation: (body: { name: string; area: string; lat: number; lng: number }) =>
    request("/household/location", { method: "PUT", body: JSON.stringify(body) }),
  getCategories: () => request("/categories"),
  getSpecialsByCategory: (category: string, limit = 30) =>
    request(`/specials?category=${encodeURIComponent(category)}&limit=${limit}`),
  getSpecialsLimited: (limit: number) => request(`/specials?limit=${limit}`),
  browseSpecials: (p: { categories?: string[]; tags?: string[]; store_id?: number | null; sort?: string; limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (p.categories?.length) qs.set("categories", p.categories.join(","));
    if (p.tags?.length) qs.set("tags", p.tags.join(","));
    if (p.store_id) qs.set("store_id", String(p.store_id));
    qs.set("sort", p.sort ?? "saving");
    qs.set("limit", String(p.limit ?? 24));
    qs.set("offset", String(p.offset ?? 0));
    return request(`/specials/browse?${qs}`);
  },
  getRadarAlerts: () => request("/radar/alerts"),
  getFamily: () => request("/family"),
  startHousehold: () => request("/family/start", { method: "POST" }),
  setMyName: (name: string) => request("/family/me", { method: "POST", body: JSON.stringify({ name }) }),
  joinFamily: (code: string, name: string) =>
    request("/family/join", { method: "POST", body: JSON.stringify({ code, name }) }),
  removeFamilyMember: (id: number) => request(`/family/members/${id}`, { method: "DELETE" }),
  newFamilyCode: () => request("/family/new-code", { method: "POST" }),
  getFavoritePrices: () => request("/radar/favorites"),
  finishTrip: () => request("/cart/finish", { method: "POST" }),
  getTrips: () => request("/cart/trips"),
  buyTripAgain: (tripId: number) => request(`/cart/trips/${tripId}/again`, { method: "POST" }),
  getCatalogProduct: (id: number) => request(`/catalog/${id}`),
  searchCatalog: (q: string, category = "") =>
    request(`/catalog/search?q=${encodeURIComponent(q)}&category=${encodeURIComponent(category)}`),
  findCatalog: (q: string, need = "") =>
    request(`/catalog/find?q=${encodeURIComponent(q)}&need=${encodeURIComponent(need)}`),
  postCartAddDeal: (product_id: number, store_id: number) =>
    request("/cart/add-deal", { method: "POST", body: JSON.stringify({ product_id, store_id }) }),
  searchProducts: (q: string) => request(`/products/search?q=${encodeURIComponent(q)}`),

  // Prices
  postPriceFix: (body: unknown) =>
    request("/prices/fix", { method: "POST", body: JSON.stringify(body) }),
  postPriceVerify: (body: unknown) =>
    request("/prices/verify", { method: "POST", body: JSON.stringify(body) }),
};
