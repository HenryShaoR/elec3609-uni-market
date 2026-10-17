import { useRef, useState } from "react";

interface TagInputProps {
  label?: string;
  tags: string[];
  onChange: (tags: string[]) => void;
  maxTags?: number;
  placeholder?: string;
  errors?: string[];
  hint?: string;
}

export function TagInput({
  label = "Tags",
  tags,
  onChange,
  maxTags = 10,
  placeholder = "Add a tag and press Enter...",
  errors,
  hint = "Press Enter or comma to add tags. Up to 10 tags.",
}: TagInputProps) {
  const [inputValue, setInputValue] = useState("");
  const [duplicateWarning, setDuplicateWarning] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const invalid = Boolean(errors?.length);

  function addTag(raw: string) {
    const trimmed = raw.trim().replace(/^#+/, ""); // strip leading hash if typed
    if (!trimmed) return;

    if (trimmed.length > 40) {
      setDuplicateWarning("Tag cannot exceed 40 characters.");
      return;
    }

    if (tags.length >= maxTags) {
      setDuplicateWarning(`Maximum of ${maxTags} tags reached.`);
      return;
    }

    const isDuplicate = tags.some(
      (t) => t.toLowerCase() === trimmed.toLowerCase(),
    );

    if (isDuplicate) {
      setDuplicateWarning(`"${trimmed}" is already added.`);
      setTimeout(() => setDuplicateWarning(null), 2500);
      setInputValue("");
      return;
    }

    setDuplicateWarning(null);
    onChange([...tags, trimmed]);
    setInputValue("");
  }

  function removeTag(indexToRemove: number) {
    onChange(tags.filter((_, i) => i !== indexToRemove));
    setDuplicateWarning(null);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTag(inputValue);
    } else if (e.key === "Backspace" && inputValue === "" && tags.length > 0) {
      e.preventDefault();
      removeTag(tags.length - 1);
    }
  }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <label className="text-sm font-medium text-ink">
          {label}{" "}
          <span className="text-xs font-normal text-ink-faint">
            ({tags.length}/{maxTags})
          </span>
        </label>
        {duplicateWarning && (
          <span className="text-xs font-medium text-warn animate-settle">
            {duplicateWarning}
          </span>
        )}
      </div>

      <div
        onClick={() => inputRef.current?.focus()}
        className={`min-h-[46px] w-full cursor-text rounded-xl border bg-surface p-2 text-sm
          transition-[border-color,box-shadow] duration-200 ease-soft flex flex-wrap items-center gap-1.5
          ${
            invalid
              ? "border-flag shadow-[0_0_0_3px_var(--color-flag-tint)]"
              : "border-line hover:border-line-strong focus-within:border-brand focus-within:shadow-[0_0_0_3px_var(--color-brand-tint)]"
          }`}
      >
        {tags.map((tag, idx) => (
          <span
            key={`${tag}-${idx}`}
            className="inline-flex items-center gap-1 rounded-lg bg-paper px-2.5 py-1 text-xs font-medium text-ink border border-line"
          >
            <span>#{tag}</span>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                removeTag(idx);
              }}
              className="ml-0.5 rounded p-0.5 text-ink-faint hover:bg-line hover:text-flag transition-colors duration-150"
              aria-label={`Remove tag ${tag}`}
            >
              <svg
                className="h-3 w-3"
                fill="none"
                viewBox="0 0 24 24"
                stroke="currentColor"
                strokeWidth={2.5}
              >
                <path
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </button>
          </span>
        ))}

        {tags.length < maxTags && (
          <input
            ref={inputRef}
            type="text"
            value={inputValue}
            onChange={(e) => {
              setInputValue(e.target.value);
              if (duplicateWarning) setDuplicateWarning(null);
            }}
            onKeyDown={handleKeyDown}
            onBlur={() => {
              if (inputValue.trim()) {
                addTag(inputValue);
              }
            }}
            placeholder={tags.length === 0 ? placeholder : "Add another..."}
            className="flex-1 min-w-[140px] bg-transparent text-sm text-ink placeholder:text-ink-faint outline-none px-1.5 py-0.5"
          />
        )}
      </div>

      {hint && !invalid && (
        <p className="text-xs leading-relaxed text-ink-soft">{hint}</p>
      )}

      {invalid && (
        <ul className="flex animate-settle flex-col gap-0.5 text-xs leading-relaxed text-flag">
          {errors!.map((message) => (
            <li key={message}>{message}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
