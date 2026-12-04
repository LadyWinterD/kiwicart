import { redirect } from "next/navigation";

/** Old link: the list lives in the Cart again. */
export default function ListPage() {
  redirect("/cart");
}
