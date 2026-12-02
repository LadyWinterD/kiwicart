// Browser calls go through the Next.js "/backend" rewrite (see next.config.mjs),
// so the app also works when opened from another device (e.g. a phone).
const BASE = process.env.NEXT_PUBLIC_API_URL ?? "/backend";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "Content-Type": "application/json", ...init?.headers },
    ...init,
  });
  if (!res.ok) {
    const text = await res.text();
    throw new Error(`API ${path} → ${res.status}: ${text}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  // Household
  getHousehold: () => request("/household"),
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
  deleteCartItem: (id: number) =>
    request(`/cart/${id}`, { method: "DELETE" }),
  patchCartCheck: (id: number) =>
    request(`/cart/${id}/check`, { method: "PATCH" }),
  postCartOptimize: () =>
    request("/cart/optimize", { method: "POST" }),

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

  // Prices
  postPriceFix: (body: unknown) =>
    request("/prices/fix", { method: "POST", body: JSON.stringify(body) }),
  postPriceVerify: (body: unknown) =>
    request("/prices/verify", { method: "POST", body: JSON.stringify(body) }),
};
