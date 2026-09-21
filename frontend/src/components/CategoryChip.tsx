import { CategoryIcon } from "./CategoryIcon";
import { categoryStyle } from "../lib/categories";

export function CategoryChip({ slug, name }: { slug: string; name: string }) {
  return (
    <span
      style={categoryStyle(slug)}
      className="inline-flex max-w-full items-center gap-1 rounded-md px-1.5 py-0.5
        text-[11px] font-medium"
    >
      <CategoryIcon slug={slug} className="size-3 shrink-0" />
      <span className="truncate">{name}</span>
    </span>
  );
}
