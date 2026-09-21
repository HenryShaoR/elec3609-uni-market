import { useEffect, useId, useRef } from "react";

const LENGTH = 6;

interface Props {
  value: string;
  onChange: (value: string) => void;
  onComplete?: (value: string) => void;
  invalid?: boolean;
  disabled?: boolean;
  autoFocus?: boolean;
}

export function CodeInput({
  value,
  onChange,
  onComplete,
  invalid = false,
  disabled = false,
  autoFocus = false,
}: Props) {
  const id = useId();
  const boxes = useRef<(HTMLInputElement | null)[]>([]);

  useEffect(() => {
    if (autoFocus) boxes.current[0]?.focus();
  }, [autoFocus]);

  const digits = value.padEnd(LENGTH, " ").slice(0, LENGTH).split("");

  const commit = (next: string) => {
    onChange(next);
    if (next.length === LENGTH) onComplete?.(next);
  };

  const focusAt = (index: number) => {
    const target = boxes.current[Math.min(Math.max(index, 0), LENGTH - 1)];
    target?.focus();
    target?.select();
  };

  const handleInput =
    (index: number) => (event: React.ChangeEvent<HTMLInputElement>) => {
      const typed = event.target.value.replace(/\D/g, "");
      if (!typed) return;

      const chars = value.padEnd(LENGTH, " ").split("");
      let cursor = index;
      for (const char of typed) {
        if (cursor >= LENGTH) break;
        chars[cursor] = char;
        cursor += 1;
      }
      commit(chars.join("").replace(/ +$/, "").trimEnd());
      focusAt(cursor);
    };

  const handleKeyDown =
    (index: number) => (event: React.KeyboardEvent<HTMLInputElement>) => {
      if (event.key === "Backspace") {
        event.preventDefault();
        const chars = value.padEnd(LENGTH, " ").split("");
        if (chars[index] !== " " && chars[index] !== undefined) {
          chars[index] = " ";
          commit(chars.join("").trimEnd());
          return;
        }
        if (index > 0) {
          chars[index - 1] = " ";
          commit(chars.join("").trimEnd());
          focusAt(index - 1);
        }
        return;
      }
      if (event.key === "ArrowLeft") {
        event.preventDefault();
        focusAt(index - 1);
      }
      if (event.key === "ArrowRight") {
        event.preventDefault();
        focusAt(index + 1);
      }
    };

  const handlePaste = (event: React.ClipboardEvent<HTMLInputElement>) => {
    event.preventDefault();
    const pasted = event.clipboardData
      .getData("text")
      .replace(/\D/g, "")
      .slice(0, LENGTH);
    if (!pasted) return;
    commit(pasted);
    focusAt(pasted.length);
  };

  return (
    <div
      role="group"
      aria-label="6-digit code"
      className="flex justify-between gap-2 sm:gap-3"
    >
      {digits.map((digit, index) => (
        <input
          key={index}
          ref={(element) => {
            boxes.current[index] = element;
          }}
          id={index === 0 ? id : undefined}
          value={digit.trim()}
          onChange={handleInput(index)}
          onKeyDown={handleKeyDown(index)}
          onPaste={handlePaste}
          onFocus={(event) => event.target.select()}
          disabled={disabled}
          inputMode="numeric"
          autoComplete={index === 0 ? "one-time-code" : "off"}
          maxLength={1}
          aria-label={`Digit ${index + 1}`}
          aria-invalid={invalid}
          style={{ animationDelay: `${index * 45}ms` }}
          className={`h-14 w-full animate-pop rounded-xl border bg-surface text-center text-xl
            font-semibold tabular-nums text-ink outline-none
            transition-[border-color,box-shadow,transform] duration-200 ease-soft
            disabled:opacity-55
            ${
              invalid
                ? "border-flag shadow-[0_0_0_3px_var(--color-flag-tint)]"
                : "border-line hover:border-line-strong focus:-translate-y-0.5 focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)]"
            }`}
        />
      ))}
    </div>
  );
}
