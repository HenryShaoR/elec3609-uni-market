export const CONDITION_LABELS: Record<string, string> = {
  new: "New",
  like_new: "Like new",
  good: "Good",
  fair: "Fair",
};

export const STATUS_LABELS: Record<string, string> = {
  available: "Available",
  reserved: "Reserved",
  sold: "Sold",
};

export const STATUS_BADGE =
  "inline-block min-w-[4.75rem] rounded-md border px-2 py-0.5 text-center text-xs font-semibold";

export const STATUS_STYLES: Record<string, string> = {
  available: "border-brand bg-brand-tint text-brand-dark",
  reserved: "border-warn bg-warn-tint text-warn",
  sold: "border-ink-faint bg-ink-faint/15 text-ink-soft",
};

export function formatMoney(value: string | number, withCents = false) {
  return new Intl.NumberFormat("en-AU", {
    style: "currency",
    currency: "AUD",
    minimumFractionDigits: withCents ? 2 : 0,
  }).format(Number(value));
}

export function formatDateTime(iso: string) {
  return new Intl.DateTimeFormat("en-AU", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(iso));
}

export function formatDate(iso: string) {
  return new Intl.DateTimeFormat("en-AU", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(iso));
}
