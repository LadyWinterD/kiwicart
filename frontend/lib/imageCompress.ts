/**
 * Client-side image compression.
 * Resizes and JPEG-compresses a File to under targetBytes (default 200 KB).
 * Returns a base64 data URL (without the prefix) suitable for the Gemini API.
 */
export async function compressImage(
  file: File,
  targetBytes = 200 * 1024,
  maxDimension = 1024
): Promise<string> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    const url = URL.createObjectURL(file);

    img.onload = () => {
      URL.revokeObjectURL(url);

      // Scale down to maxDimension while keeping aspect ratio
      let { width, height } = img;
      if (width > maxDimension || height > maxDimension) {
        const scale = maxDimension / Math.max(width, height);
        width = Math.round(width * scale);
        height = Math.round(height * scale);
      }

      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const ctx = canvas.getContext("2d");
      if (!ctx) return reject(new Error("Canvas context unavailable"));
      ctx.drawImage(img, 0, 0, width, height);

      // Try decreasing quality until under targetBytes
      let quality = 0.85;
      const tryCompress = () => {
        canvas.toBlob(
          (blob) => {
            if (!blob) return reject(new Error("Canvas toBlob failed"));
            if (blob.size <= targetBytes || quality <= 0.3) {
              const reader = new FileReader();
              reader.onload = (e) => {
                const dataUrl = e.target?.result as string;
                // Strip the data:image/jpeg;base64, prefix
                resolve(dataUrl.split(",")[1]);
              };
              reader.readAsDataURL(blob);
            } else {
              quality -= 0.1;
              tryCompress();
            }
          },
          "image/jpeg",
          quality
        );
      };
      tryCompress();
    };

    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Image load failed"));
    };

    img.src = url;
  });
}

/** Returns approximate file size in KB for display */
export function kbSize(base64: string): number {
  return Math.round((base64.length * 3) / 4 / 1024);
}
