import { Button } from "./Button";

type PageSlot = number | "gap";

function pageWindow(current: number, total: number, span = 1): PageSlot[] {
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1);
  }

  const pages = new Set<number>([1, total]);
  for (let page = current - span; page <= current + span; page += 1) {
    if (page > 1 && page < total) pages.add(page);
  }
  if (current <= span + 2) {
    for (let page = 2; page <= span + 3; page += 1) pages.add(page);
  }
  if (current >= total - span - 1) {
    for (let page = total - span - 2; page < total; page += 1) {
      if (page > 1) pages.add(page);
    }
  }

  const ordered = [...pages]
    .filter((page) => page >= 1 && page <= total)
    .sort((a, b) => a - b);
  const slots: PageSlot[] = [];
  let previous = 0;
  for (const page of ordered) {
    if (previous && page - previous > 1) slots.push("gap");
    slots.push(page);
    previous = page;
  }
  return slots;
}

export function Pagination({
  current,
  pages,
  total,
  from,
  to,
  onChange,
}: {
  current: number;
  pages: number;
  total: number;
  from: number;
  to: number;
  onChange: (page: number) => void;
}) {
  return (
    <nav className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
      <span className="text-sm tabular-nums text-ink-soft">
        Showing {from}–{to} of {total} products
      </span>
      <div className="flex items-center gap-1.5">
        <Button
          variant="ghost"
          disabled={current <= 1}
          onClick={() => onChange(current - 1)}
        >
          ‹ Previous
        </Button>
        {pageWindow(current, pages).map((slot, index) =>
          slot === "gap" ? (
            <span
              key={`gap-${index}`}
              aria-hidden
              className="px-1 text-sm text-ink-faint"
            >
              …
            </span>
          ) : slot === current ? (
            <form
              key={slot}
              onSubmit={(e) => {
                e.preventDefault();
                const form = e.currentTarget;
                const input = form.elements.namedItem(
                  "page",
                ) as HTMLInputElement;
                const val = parseInt(input.value, 10);
                if (!isNaN(val) && val >= 1 && val <= pages) {
                  onChange(val);
                } else {
                  input.value = String(current);
                }
              }}
            >
              <input
                name="page"
                type="number"
                min={1}
                max={pages}
                defaultValue={current}
                aria-label="Current page"
                onBlur={(e) => {
                  const val = parseInt(e.currentTarget.value, 10);
                  if (
                    !isNaN(val) &&
                    val >= 1 &&
                    val <= pages &&
                    val !== current
                  ) {
                    onChange(val);
                  } else {
                    e.currentTarget.value = String(current);
                  }
                }}
                className="size-9 rounded-lg border border-brand bg-brand-tint text-center text-sm font-medium tabular-nums text-brand-dark outline-none focus:ring-2 focus:ring-brand/50 [appearance:textfield] [&::-webkit-inner-spin-button]:appearance-none [&::-webkit-outer-spin-button]:appearance-none"
              />
            </form>
          ) : (
            <button
              key={slot}
              type="button"
              aria-label={`Page ${slot}`}
              onClick={() => onChange(slot as number)}
              className="size-9 rounded-lg border border-line bg-surface text-sm tabular-nums text-ink-soft transition-colors duration-200 hover:border-line-strong hover:text-ink cursor-pointer"
            >
              {slot}
            </button>
          ),
        )}
        <Button
          variant="ghost"
          disabled={current >= pages}
          onClick={() => onChange(current + 1)}
        >
          Next ›
        </Button>
      </div>
    </nav>
  );
}
