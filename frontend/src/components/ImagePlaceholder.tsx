export function ImagePlaceholder({ className = "" }: { className?: string }) {
  return (
    <div
      className={`shrink-0 rounded-xl bg-linear-to-br from-line to-surface ${className}`}
    />
  );
}
