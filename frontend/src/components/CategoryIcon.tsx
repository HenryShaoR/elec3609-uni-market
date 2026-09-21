const PATHS: Record<string, React.ReactNode> = {
  textbooks: (
    <>
      <path d="M4 5a2 2 0 0 1 2-2h11v16H6a2 2 0 0 0-2 2z" />
      <path d="M17 3h2a1 1 0 0 1 1 1v15a1 1 0 0 1-1 1h-2" />
      <path d="M8 7h5M8 10h5" />
    </>
  ),
  electronics: (
    <>
      <rect x="7" y="7" width="10" height="10" rx="1.5" />
      <path d="M10 4v3M14 4v3M10 17v3M14 17v3M4 10h3M4 14h3M17 10h3M17 14h3" />
    </>
  ),
  furniture: (
    <>
      <path d="M5 11V6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v5" />
      <path d="M4 11h16v5H4z" />
      <path d="M6 16v4M18 16v4" />
    </>
  ),
  clothing: (
    <>
      <path d="M9 3 5 5 3 9l3 1.5V21h12V10.5L21 9l-2-4-4-2" />
      <path d="M9 3a3 3 0 0 0 6 0" />
    </>
  ),
  appliances: (
    <>
      <path d="M6 8h9l2 3v8a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2z" />
      <path d="M8 8V5a2 2 0 0 1 2-2h3" />
      <path d="M9 15h5" />
    </>
  ),
  sports: (
    <>
      <circle cx="12" cy="12" r="8.5" />
      <path d="M12 3.5c3 3 3 14 0 17M4 8c5 2 11 2 16 0M4 16c5-2 11-2 16 0" />
    </>
  ),
  other: (
    <>
      <path d="m12 3 8 4.5v9L12 21l-8-4.5v-9z" />
      <path d="m4 7.5 8 4.5 8-4.5M12 12v9" />
    </>
  ),
};

export function CategoryIcon({
  slug,
  className = "size-3.5",
}: {
  slug: string;
  className?: string;
}) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      {PATHS[slug] ?? PATHS.other}
    </svg>
  );
}
