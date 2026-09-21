import { Star as LucideStar } from "lucide-react";
export function Stars({
  score,
  className = "size-3.5",
}: {
  score: number;
  className?: string;
}) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-hidden>
      {[1, 2, 3, 4, 5].map((position) => {
        const fill = Math.min(Math.max(score - position + 1, 0), 1);
        return (
          <span key={position} className={`relative block ${className}`}>
            <Star
              className={`absolute inset-0 ${className} text-line-strong`}
              filled
            />
            <span
              className="absolute inset-0 overflow-hidden"
              style={{ width: `${fill * 100}%` }}
            >
              <Star
                className={`absolute inset-0 ${className} text-brand`}
                filled
              />
            </span>
          </span>
        );
      })}
    </span>
  );
}

function Star({ className, filled }: { className: string; filled?: boolean }) {
  return (
    <LucideStar
      className={className}
      fill={filled ? "currentColor" : "none"}
      strokeWidth={0}
    />
  );
}
