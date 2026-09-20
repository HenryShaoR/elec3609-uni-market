export function categoryStyle(slug: string) {
  return {
    color: `var(--cat-${slug}, var(--cat-fg))`,
    backgroundColor: `var(--cat-${slug}-bg, var(--cat-bg))`,
  }
}
