export type PageSlot = number | "gap";

export function pageWindow(
  current: number,
  total: number,
  span = 1,
): PageSlot[] {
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
