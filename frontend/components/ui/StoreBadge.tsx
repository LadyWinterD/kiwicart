const STYLES: Record<string, string> = {
  paknsave: "bg-yellow-400 text-black",
  woolworths: "bg-green-600 text-white",
  newworld: "bg-red-600 text-white",
};

export default function StoreBadge({ store }: { store: string }) {
  const key = store.replace(/[^a-z]/gi, "").toLowerCase();
  const style = STYLES[key] ?? "bg-gray-200 text-gray-700";
  return (
    <span
      className={`inline-flex w-max items-center whitespace-nowrap rounded-md px-1.5 py-1 text-[10px] font-extrabold leading-none ${style}`}
    >
      {store}
    </span>
  );
}
