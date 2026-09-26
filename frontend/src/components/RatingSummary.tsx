import { Stars } from "./Stars";

interface RatingSummaryProps {
  score: number;
  count: number;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const STAR_SIZES = {
  sm: "size-3.5",
  md: "size-4",
  lg: "size-5",
};

const SCORE_SIZES = {
  sm: "text-xs",
  md: "text-base",
  lg: "text-lg",
};

export function RatingSummary({
  score,
  count,
  size = "md",
  className = "",
}: RatingSummaryProps) {
  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      <Stars score={score} className={STAR_SIZES[size]} />
      <span
        className={`font-semibold tabular-nums text-ink ${SCORE_SIZES[size]}`}
      >
        {score} <span className="font-normal text-ink-faint">/ 5</span>
      </span>
      <span
        className={`text-ink-faint ${size === "lg" ? "text-sm" : "text-xs"}`}
      >
        · {count} {count === 1 ? "rating" : "ratings"}
      </span>
    </div>
  );
}
