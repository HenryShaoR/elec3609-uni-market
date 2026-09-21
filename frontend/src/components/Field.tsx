import { useId, useState } from "react";
import type { InputHTMLAttributes, ReactNode } from "react";

interface Props extends Omit<InputHTMLAttributes<HTMLInputElement>, "id"> {
  label: string;
  hint?: ReactNode;
  errors?: string[];
  note?: ReactNode;
  status?: ReactNode;
}

export function Field({
  label,
  hint,
  errors,
  note,
  status,
  className = "",
  ...rest
}: Props) {
  const id = useId();
  const describedBy = [
    errors?.length ? `${id}-error` : null,
    hint ? `${id}-hint` : null,
  ]
    .filter(Boolean)
    .join(" ");
  const invalid = Boolean(errors?.length);

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <label htmlFor={id} className="text-sm font-medium text-ink">
          {label}
        </label>
        {status}
      </div>

      <input
        {...rest}
        id={id}
        aria-invalid={invalid}
        aria-describedby={describedBy || undefined}
        className={`w-full rounded-xl border bg-surface px-3.5 py-2.5 text-sm text-ink
          placeholder:text-ink-faint outline-none
          transition-[border-color,box-shadow,background-color] duration-200 ease-soft
          ${
            invalid
              ? "border-flag shadow-[0_0_0_3px_var(--color-flag-tint)]"
              : "border-line hover:border-line-strong focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)]"
          }
          ${className}`}
      />

      {note}

      {hint && !invalid && (
        <p id={`${id}-hint`} className="text-xs leading-relaxed text-ink-soft">
          {hint}
        </p>
      )}

      {invalid && (
        <ul
          id={`${id}-error`}
          className="flex animate-settle flex-col gap-0.5 text-xs leading-relaxed text-flag"
        >
          {errors!.map((message) => (
            <li key={message}>{message}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

interface PasswordProps extends Props {
  value: string;
}

export function PasswordField({ value, ...props }: PasswordProps) {
  const [revealed, setRevealed] = useState(false);

  return (
    <Field
      {...props}
      value={value}
      type={revealed ? "text" : "password"}
      status={
        <button
          type="button"
          onClick={() => setRevealed((shown) => !shown)}
          className="text-xs font-medium text-ink-soft underline-offset-2 transition-colors
            duration-150 hover:text-ink hover:underline cursor-pointer"
        >
          {revealed ? "Hide" : "Show"}
        </button>
      }
    />
  );
}
