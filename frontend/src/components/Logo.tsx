export function Logo({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-2 font-semibold tracking-tight ${className}`}
    >
      <span
        aria-hidden
        className="grid size-7 place-items-center rounded-lg bg-brand text-white"
      >
        <svg
          viewBox="0 0 24 24"
          className="size-4"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M4 8h11a4 4 0 0 1 0 8H9" />
          <path d="m12 13-3 3 3 3" />
        </svg>
      </span>
      UniMarket
    </span>
  );
}
