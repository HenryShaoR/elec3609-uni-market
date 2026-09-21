import type { CSSProperties } from "react";

export function categoryStyle(slug: string): CSSProperties {
  return {
    color: `var(--cat-${slug}, var(--cat-fg))`,
    backgroundColor: `var(--cat-${slug}-bg, var(--cat-bg))`,
  };
}

export function chipVariables(slug?: string): CSSProperties {
  return {
    "--chip": slug ? `var(--cat-${slug}, var(--cat-fg))` : "var(--color-ink)",
  } as CSSProperties;
}
