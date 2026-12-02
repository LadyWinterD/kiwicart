"use client";

import { useRef, useState } from "react";
import { compressImage } from "@/lib/imageCompress";

interface Props {
  productId: number;
  productName: string;
  currentPrice: number;
  onClose: () => void;
  onVerified: (newPrice: number, verifiedAt: string) => void;
}

type Method = "manual" | "photo";

export default function PriceFixModal({
  productId,
  productName,
  currentPrice,
  onClose,
  onVerified,
}: Props) {
  const [method, setMethod] = useState<Method>("manual");
  const [manualPrice, setManualPrice] = useState("");
  const [status, setStatus] = useState<"idle" | "loading" | "success" | "error">("idle");
  const [message, setMessage] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  // ── Manual submission ───────────────────────────────────────
  const submitManual = async () => {
    const price = parseFloat(manualPrice);
    if (isNaN(price) || price < 0.1) {
      setMessage("Enter a valid price (min $0.10)");
      return;
    }
    if (price > currentPrice * 2) {
      setMessage(`Price must be under $${(currentPrice * 2).toFixed(2)} (2× current)`);
      return;
    }

    setStatus("loading");
    setMessage("");
    try {
      const res = await fetch("/api/prices/fix", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId, reported_price: price, method: "manual" }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? "Submission failed");
      setStatus("success");
      setMessage(`✓ Price updated to $${price.toFixed(2)}`);
      onVerified(price, data.verified_at);
    } catch (e: unknown) {
      setStatus("error");
      setMessage(e instanceof Error ? e.message : "Submission failed");
    }
  };

  // ── Photo submission ────────────────────────────────────────
  const handlePhoto = async (file: File) => {
    setStatus("loading");
    setMessage("Compressing & scanning shelf tag…");
    try {
      const base64 = await compressImage(file);
      const res = await fetch("/api/prices/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ product_id: productId, image_base64: base64 }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail ?? "Verification failed");
      setStatus("success");
      setMessage(
        `✓ Verified $${data.verified_price.toFixed(2)} from shelf tag${
          data.is_special && data.special_label ? ` (${data.special_label})` : ""
        }`
      );
      onVerified(data.verified_price, data.verified_at);
    } catch (e: unknown) {
      setStatus("error");
      setMessage(e instanceof Error ? e.message : "Verification failed");
    }
  };

  return (
    <>
      {/* Backdrop */}
      <div className="fixed inset-0 z-50 bg-ink/50 backdrop-blur-sm" onClick={onClose} />

      {/* Modal */}
      <div className="fixed inset-x-4 top-1/2 -translate-y-1/2 z-50 mx-auto max-w-sm rounded-3xl bg-white p-5 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-base font-extrabold">✏️ Fix Price</h3>
            <p className="mt-0.5 max-w-[220px] truncate text-xs text-muted">{productName}</p>
          </div>
          <button
            onClick={onClose}
            className="text-2xl leading-none text-[#c3cbc6] hover:text-ink"
          >
            ×
          </button>
        </div>

        <p className="mb-4 rounded-lg bg-canvas px-3 py-2 text-xs text-muted">
          Current price: <strong>${currentPrice.toFixed(2)}</strong>
        </p>

        {/* Method toggle */}
        <div className="mb-4 flex overflow-hidden rounded-xl border border-line p-1 gap-1">
          {(["manual", "photo"] as Method[]).map((m) => (
            <button
              key={m}
              onClick={() => { setMethod(m); setMessage(""); setStatus("idle"); }}
              className={`flex-1 rounded-lg py-2 text-sm font-extrabold transition-colors ${
                method === m
                  ? "bg-brand text-white"
                  : "bg-white text-[#667168] hover:bg-canvas"
              }`}
            >
              {m === "manual" ? "✏️ Type price" : "📷 Scan tag"}
            </button>
          ))}
        </div>

        {/* Manual input */}
        {method === "manual" && (
          <div className="space-y-3">
            <div className="relative">
              <span className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 font-medium">$</span>
              <input
                type="number"
                step="0.01"
                min="0.10"
                placeholder={currentPrice.toFixed(2)}
                value={manualPrice}
                onChange={(e) => setManualPrice(e.target.value)}
                className="w-full rounded-xl border border-line bg-canvas py-2.5 pl-7 pr-4 text-sm font-semibold focus:border-brand focus:outline-none focus:ring-2 focus:ring-brand/30"
                onKeyDown={(e) => e.key === "Enter" && submitManual()}
              />
            </div>
            <p className="text-xs text-gray-400">
              Sanity check: max accepted is ${(currentPrice * 2).toFixed(2)}
            </p>
            <button
              onClick={submitManual}
              disabled={status === "loading" || status === "success"}
              className="w-full rounded-xl bg-brand py-2.5 text-sm font-extrabold text-white shadow-brand transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {status === "loading" ? "Submitting…" : "Submit Price Fix"}
            </button>
          </div>
        )}

        {/* Photo input */}
        {method === "photo" && (
          <div className="space-y-3">
            <input
              ref={fileRef}
              type="file"
              accept="image/*"
              capture="environment"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handlePhoto(file);
                e.target.value = "";
              }}
            />
            <p className="text-xs text-gray-500 text-center">
              Snap the yellow shelf tag. Gemini Vision reads the price automatically.
            </p>
            <button
              onClick={() => fileRef.current?.click()}
              disabled={status === "loading" || status === "success"}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-brand py-2.5 text-sm font-extrabold text-white shadow-brand transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              {status === "loading" ? (
                <><span className="animate-spin">⏳</span> Verifying…</>
              ) : (
                <><span>📷</span> Take Shelf Tag Photo</>
              )}
            </button>
          </div>
        )}

        {/* Feedback */}
        {message && (
          <p
            className={`mt-3 text-sm text-center font-medium ${
              status === "success" ? "text-brand-dark" : "text-red-600"
            }`}
          >
            {message}
          </p>
        )}

        {status === "success" && (
          <button
            onClick={onClose}
            className="mt-3 w-full text-sm font-bold text-muted hover:text-ink"
          >
            Close
          </button>
        )}
      </div>
    </>
  );
}
