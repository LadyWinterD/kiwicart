"use client";

import { useRef, useState } from "react";
import { compressImage, kbSize } from "@/lib/imageCompress";
import Icon from "@/components/ui/Icon";

interface Props {
  onScanComplete: (items: FridgeItem[]) => void;
  onError?: (msg: string) => void;
}

export interface FridgeItem {
  name: string;
  estimated_quantity: string;
  shelf_life_days: number;
  is_staple: boolean;
  confidence: number;
}

/** Designed to sit inside the green scanner card on the Fridge page. */
export default function CameraCapture({ onScanComplete, onError }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [preview, setPreview] = useState<string | null>(null);
  const [compressedKb, setCompressedKb] = useState<number | null>(null);
  const [scanning, setScanning] = useState(false);
  const [status, setStatus] = useState<"idle" | "compressing" | "scanning" | "done" | "error">("idle");

  const handleFile = async (file: File) => {
    setStatus("compressing");
    setPreview(URL.createObjectURL(file));
    try {
      const base64 = await compressImage(file);
      setCompressedKb(kbSize(base64));
      setStatus("scanning");
      setScanning(true);

      const res = await fetch("/api/fridge/scan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ image_base64: base64 }),
      });

      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "Scan failed" }));
        throw new Error(err.detail ?? "Scan failed");
      }

      const data = await res.json();
      setStatus("done");
      onScanComplete(data.items ?? []);
    } catch (e: unknown) {
      setStatus("error");
      const msg = e instanceof Error ? e.message : "Unknown error";
      onError?.(msg);
    } finally {
      setScanning(false);
    }
  };

  return (
    <div>
      {/* Hidden file input: camera on mobile, file picker on desktop */}
      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) handleFile(file);
          e.target.value = ""; // allow re-scan
        }}
      />

      {/* Capture button */}
      <button
        onClick={() => inputRef.current?.click()}
        disabled={scanning}
        className="flex w-full items-center justify-center gap-2 rounded-xl bg-white py-3 text-sm font-extrabold text-brand transition-opacity hover:opacity-90 disabled:opacity-60"
      >
        {scanning ? (
          <>
            <span className="animate-spin">⏳</span>
            <span>Scanning fridge…</span>
          </>
        ) : (
          <>
            <Icon name="camera" size={20} />
            <span>Scan My Fridge</span>
          </>
        )}
      </button>

      {/* Preview + status */}
      {preview && (
        <div className="relative mt-3 overflow-hidden rounded-xl border border-white/20">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={preview} alt="Fridge preview" className="max-h-48 w-full object-cover" />
          {status === "compressing" && (
            <div className="absolute inset-0 flex items-center justify-center bg-black/40">
              <span className="text-sm font-bold text-white">Compressing…</span>
            </div>
          )}
          {status === "scanning" && (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-black/50">
              <span className="animate-pulse text-white">
                <Icon name="sparkles" size={28} />
              </span>
              <span className="text-sm font-bold text-white">Gemini Vision scanning…</span>
              {compressedKb && (
                <span className="text-xs text-white/70">{compressedKb} KB sent</span>
              )}
            </div>
          )}
        </div>
      )}

      {status === "error" && (
        <p className="mt-2 text-center text-xs font-semibold text-amber-200">
          Scan failed. Check your Gemini API key or try again.
        </p>
      )}
    </div>
  );
}
