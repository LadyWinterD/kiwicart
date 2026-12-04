const CHAINS: { key: string; label: string; style: string }[] = [
  { key: "paknsave", label: "PAK'nSAVE", style: "bg-yellow-400 text-black" },
  { key: "woolworths", label: "Woolworths", style: "bg-green-600 text-white" },
  { key: "countdown", label: "Woolworths", style: "bg-green-600 text-white" },
  { key: "newworld", label: "New World", style: "bg-red-600 text-white" },
];

/** Chain badge. Accepts any form of the name ("New", "New World Miramar", "PAK'nSAVE Kilbirnie"). */
export default function StoreBadge({ store }: { store: string }) {
  const flat = store.replace(/[^a-z]/gi, "").toLowerCase();
  const chain =
    CHAINS.find((c) => flat.includes(c.key)) ??
    (flat === "new" ? CHAINS[3] : flat.startsWith("pak") ? CHAINS[0] : flat.startsWith("wool") ? CHAINS[1] : null);
  return (
    <span
      className={`inline-flex w-max items-center whitespace-nowrap rounded-md px-1.5 py-1 text-[10px] font-extrabold leading-none ${
        chain?.style ?? "bg-gray-200 text-gray-700"
      }`}
    >
      {chain?.label ?? store}
    </span>
  );
}
