import { CONDITION_LABELS } from "../lib/product";

const LEVELS: Record<string, number> = {
  new: 4,
  like_new: 3,
  good: 2,
  fair: 1,
};

export function ConditionMeter({
  condition,
  showLabel = true,
}: {
  condition: string;
  showLabel?: boolean;
}) {
  const level = LEVELS[condition] ?? 0;
  const label = CONDITION_LABELS[condition] ?? condition;

  return (
    <span className="inline-flex items-center gap-1.5">
      <span
        role="img"
        aria-label={`Condition: ${label}`}
        className="inline-flex items-center gap-[2px]"
      >
        {[1, 2, 3, 4].map((step) => (
          <span
            key={step}
            className={`h-2.5 w-[3px] rounded-[1px] ${
              step <= level ? "bg-ink-soft" : "bg-line-strong"
            }`}
          />
        ))}
      </span>
      {showLabel && (
        <span aria-hidden className="whitespace-nowrap">
          {label}
        </span>
      )}
    </span>
  );
}
