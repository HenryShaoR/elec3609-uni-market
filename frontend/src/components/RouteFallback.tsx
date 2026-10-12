export function RouteFallback() {
  return (
    <div role="status" className="flex justify-center py-24">
      <span
        aria-hidden
        className="size-6 animate-spin rounded-full border-2 border-line-strong border-t-brand-deep"
      />
      <span className="sr-only">Loading…</span>
    </div>
  );
}
