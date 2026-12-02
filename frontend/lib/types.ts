export type LifestyleTag = "kids" | "pets" | "fitness" | "plant-based" | "zero-cook";

export interface Household {
  suburb: string;
  city: string;
  loyalty_enabled: boolean;
  lifestyle_tags: LifestyleTag[];
  meals_per_week: number;
  servings: number;
}

export interface Store {
  id: number;
  name: string;
  suburb: string;
  city: string;
  lat?: number;
  lng?: number;
  loyalty_card?: string;
}

export interface Product {
  id: number;
  store_id: number;
  name: string;
  brand?: string;
  category?: string;
  aisle?: string;
  unit_price?: number;
  pack_price?: number;
  pack_size?: string;
  is_special: boolean;
  discount_pct?: number;
  special_ends?: string;
  shelf_life_days?: number;
  is_freezable: boolean;
  lifestyle_tags: LifestyleTag[];
  verified_price?: number;
  verified_by?: string;
}

export interface Recipe {
  id: number;
  name: string;
  description?: string;
  prep_mins?: number;
  servings: number;
  tags: LifestyleTag[];
  image_url?: string;
  estimated_cost?: number;
}

export interface CartItem {
  id: number;
  product_id?: number;
  recipe_id?: number;
  quantity: number;
  store_id?: number;
  checked: boolean;
  product?: Product;
}

export interface OptimizeResult {
  one_stop: { store: Store; total: number };
  split_basket: { items: { product_id: number; store: Store; price: number }[]; total: number };
  savings: number;
}
