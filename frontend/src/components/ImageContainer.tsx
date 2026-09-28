import { useState } from "react";

export function ImageContainer({
  src,
  alt,
  className = "size-16",
}: {
  src?: string | null | undefined;
  alt?: string | null | undefined;
  className?: string | null | undefined;
}) {
  const [failedSrc, setFailedSrc] = useState<string | null>(null);
  const canDisplay = !!src && src !== failedSrc;

  return (
    <div
      className={`shrink-0 bg-linear-to-br from-line to-surface ${className}`}
    >
      {canDisplay && (
        <img
          src={src}
          alt={alt || ""}
          onError={() => setFailedSrc(src)}
          className={`object-cover ${className}`}
        />
      )}
    </div>
  );
}
