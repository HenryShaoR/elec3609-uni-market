function monthsSince(iso: string) {
  const joined = new Date(iso);
  const now = new Date();
  return (
    (now.getFullYear() - joined.getFullYear()) * 12 +
    (now.getMonth() - joined.getMonth()) -
    (now.getDate() < joined.getDate() ? 1 : 0)
  );
}

export function memberFor(iso: string) {
  const months = monthsSince(iso);
  if (months < 1) return "New this month";
  if (months < 12) return `${months} ${months === 1 ? "month" : "months"}`;
  const years = Math.floor(months / 12);
  return `${years} ${years === 1 ? "year" : "years"}`;
}

export function joinedLabel(iso: string) {
  const months = monthsSince(iso);
  if (months < 1) return "joined this month";
  if (months < 12) {
    return `joined ${months} ${months === 1 ? "month" : "months"} ago`;
  }
  const years = Math.floor(months / 12);
  return `joined ${years} ${years === 1 ? "year" : "years"} ago`;
}
