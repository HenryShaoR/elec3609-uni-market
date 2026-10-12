import type { ButtonHTMLAttributes } from "react";

type Variant = "primary" | "ghost" | "danger" | "success";

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  loading?: boolean;
  full?: boolean;
}

const base =
  "relative inline-flex items-center justify-center gap-2 overflow-hidden rounded-xl px-4 py-2.5 " +
  "text-sm font-medium transition-[background-color,border-color,color,box-shadow,transform] " +
  "duration-200 ease-soft " +
  "disabled:cursor-not-allowed disabled:opacity-55 disabled:hover:translate-y-0 " +
  "active:scale-[0.985] active:duration-75 cursor-pointer";

const variants: Record<Variant, string> = {
  primary:
    "bg-brand-deep text-white shadow-xs hover:-translate-y-px " +
    "hover:bg-brand-deeper hover:shadow-glow",
  ghost:
    "border border-line bg-surface text-ink hover:-translate-y-px hover:border-line-strong " +
    "hover:shadow-press",
  danger:
    "border border-flag/40 bg-surface text-flag hover:-translate-y-px hover:border-flag " +
    "hover:bg-flag-tint hover:shadow-glow-flag",
  success:
    "border border-brand/40 bg-surface text-brand-dark hover:-translate-y-px hover:border-brand " +
    "hover:bg-brand-tint hover:shadow-glow",
};

export function Button({
  variant = "primary",
  loading = false,
  full = false,
  disabled,
  children,
  className = "",
  ...rest
}: Props) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={`${base} ${variants[variant]} ${full ? "w-full" : ""} ${className}`}
    >
      {loading && (
        <>
          <span
            aria-hidden
            className="size-4 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
          <span
            aria-hidden
            className="pointer-events-none absolute inset-y-0 -left-1/3 w-1/3 animate-sweep
              bg-linear-to-r from-transparent via-white/18 to-transparent"
          />
        </>
      )}
      {children}
    </button>
  );
}
