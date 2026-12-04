import { redirect } from "next/navigation";

/** The fridge pages are gone; old links go to Recipes. */
export default function FridgePage() {
  redirect("/discover");
}
