/**
 * Food photo taken from the 3x3 sprite sheet in /public/images.
 * The backend has no product/recipe images yet, so each item gets a
 * stable slot (0-8) derived from its id.
 */
export function slotFor(id: number): number {
  return Math.abs(id) % 9;
}

interface Props {
  slot: number;
  className?: string;
  style?: React.CSSProperties;
}

export default function Photo({ slot, className = "", style }: Props) {
  const x = (slot % 3) * 50;
  const y = Math.floor(slot / 3) * 50;
  return (
    <div
      aria-hidden="true"
      className={`bg-[#eef3ee] bg-no-repeat ${className}`}
      style={{
        backgroundImage: "url(/images/kiwicart-food-grid.png)",
        backgroundSize: "300% 300%",
        backgroundPosition: `${x}% ${y}%`,
        ...style,
      }}
    />
  );
}
