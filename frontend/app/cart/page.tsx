"use client";

import CartChecklist from "@/components/fridge/CartChecklist";
import PastTrips from "@/components/cart/PastTrips";

/** Shopping list: per-store prices for every line; finished lists fold into Past shopping. */
export default function CartPage() {
  return (
    <div className="px-4 pb-4 pt-4">
      <h1 className="mb-3 text-xl font-extrabold leading-tight">Shopping list</h1>
      <CartChecklist />
      <PastTrips />
    </div>
  );
}
