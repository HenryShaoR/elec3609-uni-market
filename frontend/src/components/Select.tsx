import { useEffect, useId, useRef, useState } from "react";

export interface Option {
  value: string;
  label: string;
}

interface Props {
  options: Option[];
  value?: string;
  defaultValue?: string;
  onChange?: (value: string) => void;
  name?: string;
  placeholder?: string;
  ariaLabel?: string;
  className?: string;
}

export function Select({
  options,
  value,
  defaultValue = "",
  onChange,
  name,
  placeholder = "Select",
  ariaLabel,
  className = "",
}: Props) {
  const id = useId();
  const [inner, setInner] = useState(defaultValue);
  const selected = value ?? inner;

  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const root = useRef<HTMLDivElement>(null);
  const list = useRef<HTMLUListElement>(null);

  const index = Math.max(
    options.findIndex((option) => option.value === selected),
    0,
  );
  const current = options[index];

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  useEffect(() => {
    if (open)
      list.current
        ?.querySelector<HTMLElement>('[data-active="true"]')
        ?.scrollIntoView({ block: "nearest" });
  }, [open, active]);

  function choose(option: Option) {
    if (value === undefined) setInner(option.value);
    onChange?.(option.value);
    setOpen(false);
  }

  function openWith(start: number) {
    setActive(start);
    setOpen(true);
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (!open) {
      if (["Enter", " ", "ArrowDown", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        openWith(index);
      }
      return;
    }

    if (event.key === "Escape" || event.key === "Tab") {
      setOpen(false);
      return;
    }
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((position) => (position + 1) % options.length);
    }
    if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((position) => (position - 1 + options.length) % options.length);
    }
    if (event.key === "Home") {
      event.preventDefault();
      setActive(0);
    }
    if (event.key === "End") {
      event.preventDefault();
      setActive(options.length - 1);
    }
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      choose(options[active]);
    }
  }

  return (
    <div ref={root} className={`relative ${className}`}>
      {name && <input type="hidden" name={name} value={selected} />}

      <button
        type="button"
        id={id}
        role="combobox"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-label={ariaLabel}
        onClick={() => (open ? setOpen(false) : openWith(index))}
        onKeyDown={onKeyDown}
        className={`flex w-full items-center justify-between gap-2 rounded-xl border bg-surface
          px-3 py-2 text-left text-sm outline-none
          transition-[border-color,box-shadow] duration-200 ease-soft
          ${
            open
              ? "border-brand shadow-[0_0_0_3px_var(--color-brand-tint)]"
              : "border-line hover:border-line-strong"
          }`}
      >
        <span
          className={`truncate ${current?.value ? "text-ink" : "text-ink-faint"}`}
        >
          {current?.label ?? placeholder}
        </span>
        <svg
          viewBox="0 0 24 24"
          aria-hidden
          className={`size-4 shrink-0 text-ink-faint transition-transform duration-200 ease-soft ${
            open ? "rotate-180" : ""
          }`}
          fill="none"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="m6 9 6 6 6-6" />
        </svg>
      </button>

      {open && (
        <ul
          ref={list}
          id={`${id}-list`}
          role="listbox"
          aria-activedescendant={`${id}-option-${active}`}
          className="absolute z-20 mt-1.5 max-h-60 w-full origin-top animate-pop overflow-auto
            rounded-xl border border-line bg-surface p-1
            shadow-[0_18px_44px_-24px_rgb(0_0_0/0.45)] [animation-duration:0.18s]"
        >
          {options.map((option, position) => {
            const isSelected = option.value === selected;
            return (
              <li key={option.value || "any"}>
                <button
                  type="button"
                  id={`${id}-option-${position}`}
                  role="option"
                  aria-selected={isSelected}
                  data-active={position === active}
                  onMouseEnter={() => setActive(position)}
                  onClick={() => choose(option)}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2
                    text-left text-sm transition-colors duration-150
                    ${position === active ? "bg-paper text-ink" : "text-ink-soft"}`}
                >
                  <span className="truncate">{option.label}</span>
                  {isSelected && (
                    <svg
                      viewBox="0 0 24 24"
                      aria-hidden
                      className="size-4 shrink-0 text-brand"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2.4"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                    >
                      <path d="m20 6-11 11-5-5" />
                    </svg>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
