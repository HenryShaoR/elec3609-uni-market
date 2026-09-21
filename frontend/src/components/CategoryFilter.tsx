import { useState } from "react";
import { CategoryIcon } from "./CategoryIcon";
import { categoryStyle, chipVariables } from "../lib/categories";
import type { Category } from "../lib/api";

interface Props {
  categories: Category[];
  name: string;
  defaultValue?: string;
  onSelect: () => void;
}

export function CategoryFilter({
  categories,
  name,
  defaultValue = "",
  onSelect,
}: Props) {
  const [selected, setSelected] = useState(defaultValue);

  function submitLater() {
    requestAnimationFrame(() => onSelect());
  }

  function toggle(slug: string) {
    setSelected((current) => {
      if (current === slug) return "";
      return slug;
    });
    submitLater();
  }

  function reset() {
    setSelected("");
    submitLater();
  }

  return (
    <div role="group" aria-label="Category" className="flex flex-wrap gap-1.5">
      <input type="hidden" name={name} value={selected} />

      <button
        type="button"
        aria-pressed={selected === ""}
        onClick={reset}
        style={chipVariables()}
        className={`cat-chip grow basis-auto rounded-lg border px-2.5 py-1.5 text-center
          text-xs font-medium
          transition-[background-color,border-color,color,transform,box-shadow]
          duration-200 ease-soft ${selected === "" ? "border-ink bg-ink text-paper" : "cursor-pointer"}
          `}
      >
        All
      </button>

      {categories.map((category) => {
        const active = selected === category.slug;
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
              duration-200 ease-soft ${active ? "border-transparent" : ""} cursor-pointer`}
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
