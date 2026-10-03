function monthsSince(iso?: string | null) {
  if (!iso) return 0;
  const joined = new Date(iso);
  if (isNaN(joined.getTime())) return 0;
  const now = new Date();
  return (
    (now.getFullYear() - joined.getFullYear()) * 12 +
    (now.getMonth() - joined.getMonth()) -
    (now.getDate() < joined.getDate() ? 1 : 0)
  );
}

export function memberFor(iso?: string | null) {
  const months = monthsSince(iso);
  if (months < 1) return "New this month";
  if (months < 12) return `${months} ${months === 1 ? "month" : "months"}`;
  const years = Math.floor(months / 12);
  return `${years} ${years === 1 ? "year" : "years"}`;
}

export function joinedLabel(iso?: string | null) {
  const months = monthsSince(iso);
  if (months < 1) return "joined this month";
  if (months < 12) {
    return `joined ${months} ${months === 1 ? "month" : "months"} ago`;
  }
  const years = Math.floor(months / 12);
  return `joined ${years} ${years === 1 ? "year" : "years"} ago`;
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

export function formatTime(iso: string) {
  const date = new Date(iso);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}
