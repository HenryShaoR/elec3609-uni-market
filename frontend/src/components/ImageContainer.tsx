import { useState } from "react";

export function ImageContainer({
  src: originalSrc,
  alt,
  className = "size-16",
}: {
  src?: string | null | undefined;
  alt?: string | null | undefined;
  className?: string | null | undefined;
}) {
  const [src, setSrc] = useState<string | null | undefined>(originalSrc);
  return (
    <div
      className={`shrink-0 bg-linear-to-br from-line to-surface ${className}`}
    >
      {src && (
        <img
          src={src}
          alt={alt || ""}
          onError={() => setSrc(null)}
          className={`object-cover ${className}`}
        />
      )}
    </div>
  );
}
