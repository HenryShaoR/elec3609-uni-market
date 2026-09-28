export function ImageContainer({
  src,
  alt,
  className = "size-16",
}: {
  src?: string | null | undefined;
  alt?: string | null | undefined;
  className?: string | null | undefined;
}) {
  return (
    <div
      className={`shrink-0 bg-linear-to-br from-line to-surface ${className}`}
    >
      {src && (
        <img
          src={src}
          alt={alt || ""}
          className={`object-cover ${className}`}
        />
      )}
    </div>
  );
}
