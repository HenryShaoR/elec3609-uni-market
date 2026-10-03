export function AdminHeading({
  title,
  blurb,
  aside,
}: {
  title: string;
  blurb: string;
  aside?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-ink">
          {title}
        </h1>
        <p className="mt-0.5 text-sm text-ink-soft">{blurb}</p>
      </div>
      {aside}
    </div>
  );
}
