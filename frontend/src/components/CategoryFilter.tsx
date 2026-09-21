import { useState } from "react";
import { CategoryIcon } from "./CategoryIcon";
import { categoryStyle, chipVariables } from "../lib/categories";
import type { Category } from "../lib/api";

interface Props {
  categories: Category[];
  name: string;
  defaultValue?: string;
  onSelect?: () => void;
}

function parse(value: string) {
  return new Set(
    value
      .split(",")
      .map((slug) => slug.trim())
      .filter(Boolean),
  );
}

export function CategoryFilter({
  categories,
  name,
  defaultValue = "",
  onSelect,
}: Props) {
  const [selected, setSelected] = useState(() => parse(defaultValue));

  function submitLater() {
    requestAnimationFrame(() => onSelect?.());
  }

  function toggle(slug: string) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
    submitLater();
  }

  function reset() {
    setSelected(new Set());
    submitLater();
  }

  const chosen = [...selected];

  return (
    <div role="group" aria-label="Category" className="flex flex-wrap gap-1.5">
      <input type="hidden" name={name} value={chosen.join(",")} />

      <button
        type="button"
        aria-pressed={chosen.length === 0}
        onClick={reset}
        style={chipVariables()}
        className={`cat-chip grow basis-auto rounded-lg border px-2.5 py-1.5 text-center
          text-xs font-medium
          transition-[background-color,border-color,color,transform,box-shadow]
          duration-200 ease-soft ${
            chosen.length === 0 ? "border-ink bg-ink text-paper" : ""
          }`}
      >
        All
      </button>

      {categories.map((category) => {
        const active = selected.has(category.slug);
        return (
          <button
            key={category.id}
            type="button"
            aria-pressed={active}
            onClick={() => toggle(category.slug)}
            style={{
              ...chipVariables(category.slug),
              ...(active ? categoryStyle(category.slug) : {}),
            }}
            className={`cat-chip inline-flex grow basis-auto items-center justify-center gap-1.5
              rounded-lg border px-2.5 py-1.5 text-xs font-medium
              transition-[background-color,border-color,color,transform,box-shadow]
              duration-200 ease-soft ${active ? "border-transparent" : ""}`}
          >
            <span
              style={active ? undefined : categoryStyle(category.slug)}
              className="contents"
            >
              <CategoryIcon
                slug={category.slug}
                className="size-3.5 shrink-0"
              />
            </span>
            {category.name}
          </button>
        );
      })}
    </div>
  );
}
