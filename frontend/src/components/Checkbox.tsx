import { Check, Minus } from "lucide-react";
interface Props {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  indeterminate?: boolean;
  hideLabel?: boolean;
}

export function Checkbox({
  checked,
  onChange,
  label,
  indeterminate = false,
  hideLabel = true,
}: Props) {
  const on = checked || indeterminate;
  return (
    <label className="inline-flex cursor-pointer items-center gap-2">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden
        className={`grid size-5 shrink-0 place-items-center rounded-md border
          transition-[background-color,border-color,transform] duration-200 ease-soft
          peer-focus-visible:shadow-[0_0_0_3px_var(--color-brand-tint)]
          ${on ? "border-brand bg-brand text-white" : "border-line-strong bg-surface text-transparent"}`}
      >
        {indeterminate && !checked ? (
          <Minus className="size-3.5" strokeWidth={3} />
        ) : (
          <Check className="size-3.5" strokeWidth={3} />
        )}
      </span>
      <span
        className={
          hideLabel ? "sr-only" : "text-sm text-ink font-medium select-none"
        }
      >
        {label}
      </span>
    </label>
  );
}
