import { useRef, useState } from "react";

interface Props {
  ceiling: number;
  defaultMin?: string;
  defaultMax?: string;
  step?: number;
}

const THUMB_PX = 18;

function clampNumber(raw: string, fallback: number, ceiling: number) {
  const parsed = Number(raw);
  if (raw === "" || Number.isNaN(parsed)) return fallback;
  return Math.min(Math.max(parsed, 0), ceiling);
}

export function PriceRange({
  ceiling,
  defaultMin = "",
  defaultMax = "",
  step = 5,
}: Props) {
  const [low, setLow] = useState(() => clampNumber(defaultMin, 0, ceiling));
  const [high, setHigh] = useState(() =>
    clampNumber(defaultMax, ceiling, ceiling),
  );
  const track = useRef<HTMLDivElement>(null);

  const gap = () => {
    const width = track.current?.getBoundingClientRect().width ?? 0;
    if (width <= 0) return step;
    const unitsPerThumb = (THUMB_PX / width) * ceiling;
    return Math.max(Math.ceil(unitsPerThumb / step) * step, step);
  };

  const atFloor = low <= 0;
  const atCeiling = high >= ceiling;
  const leftPercent = (low / ceiling) * 100;
  const rightPercent = (high / ceiling) * 100;

  return (
    <div className="flex items-center gap-2">
      <input
        type="hidden"
        name="min_price"
        value={atFloor ? "" : String(low)}
      />
      <input
        type="hidden"
        name="max_price"
        value={atCeiling ? "" : String(high)}
      />

      <MoneyBox
        label="Minimum price"
        value={atFloor ? "" : String(low)}
        placeholder="0"
        onCommit={(raw) =>
          setLow(Math.min(clampNumber(raw, 0, ceiling), high - gap()))
        }
      />

      <div ref={track} className="range-track min-w-16 flex-1">
        <span
          aria-hidden
          className="absolute inset-x-0 h-1 rounded-full bg-line"
        />
        <span
          aria-hidden
          className="absolute h-1 rounded-full bg-brand"
          style={{ left: `${leftPercent}%`, right: `${100 - rightPercent}%` }}
        />
        <input
          type="range"
          className="range-input"
          min={0}
          max={ceiling}
          step={step}
          value={low}
          aria-label="Minimum price"
          onChange={(event) =>
            setLow(Math.min(Number(event.target.value), high - gap()))
          }
        />
        <input
          type="range"
          className="range-input"
          min={0}
          max={ceiling}
          step={step}
          value={high}
          aria-label="Maximum price"
          onChange={(event) =>
            setHigh(Math.max(Number(event.target.value), low + gap()))
          }
        />
      </div>

      <MoneyBox
        label="Maximum price"
        value={atCeiling ? "" : String(high)}
        placeholder="Any"
        onCommit={(raw) => {
          const parsed = Number(raw);
          if (raw === "" || Number.isNaN(parsed) || parsed >= ceiling) {
            setHigh(ceiling);
            return;
          }
          setHigh(Math.max(Math.min(parsed, ceiling), low + step));
        }}
      />
    </div>
  );
}

function MoneyBox({
  label,
  value,
  placeholder,
  onCommit,
}: {
  label: string;
  value: string;
  placeholder: string;
  onCommit: (raw: string) => void;
}) {
  const [draft, setDraft] = useState(value);
  const [editing, setEditing] = useState(false);

  return (
    <span className="relative w-[4.5rem] shrink-0">
      <span
        aria-hidden
        className="pointer-events-none absolute top-1/2 left-2.5 -translate-y-1/2 text-xs text-ink-faint"
      >
        $
      </span>
      <input
        type="number"
        inputMode="numeric"
        min={0}
        aria-label={label}
        value={editing ? draft : value}
        placeholder={placeholder}
        onFocus={() => {
          setDraft(value);
          setEditing(true);
        }}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={(event) => {
          setEditing(false);
          onCommit(event.target.value);
        }}
        onKeyDown={(event) => {
          if (event.key === "Enter") {
            setEditing(false);
            onCommit(event.currentTarget.value);
          }
        }}
        className="w-full rounded-xl border border-line bg-surface py-2 pr-1.5 pl-4 text-sm
          tabular-nums text-ink outline-none transition-[border-color,box-shadow] duration-200
          ease-soft hover:border-line-strong focus:border-brand
          focus:shadow-[0_0_0_3px_var(--color-brand-tint)]"
      />
    </span>
  );
}
