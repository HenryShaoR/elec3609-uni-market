import type { Order } from "../lib/api";
import { formatCountdown, useCountdown } from "../lib/orders";
import { formatDateTime } from "../lib/product";

export function OrderCompletionTimer({
  order,
  compact = false,
}: {
  order: Order;
  compact?: boolean;
}) {
  const remaining = useCountdown(
    order.completion_due_at,
    order.status === "paid",
  );
  if (!["paid", "under_review"].includes(order.status)) return null;
  const paused = order.status === "under_review";
  const seconds = paused
    ? order.completion_seconds_remaining
    : order.completion_due_at
      ? remaining
      : null;
  const label = paused
    ? "Completion paused"
    : seconds === null
      ? "Confirm receipt to complete"
      : seconds > 0
        ? "until automatic completion"
        : "Completing order…";

  return (
    <div
      className={
        compact
          ? "flex flex-col items-center gap-1"
          : "flex flex-wrap items-baseline gap-2 rounded-xl border border-warn/30 bg-warn-tint px-4 py-3"
      }
      title={
        paused
          ? "Completion paused while tickets are unresolved."
          : order.completion_due_at
            ? `Automatic completion: ${formatDateTime(order.completion_due_at)}`
            : undefined
      }
    >
      {seconds !== null && (
        <span
          className={
            compact
              ? "text-center font-mono text-xs tabular-nums text-warn-dark"
              : "font-mono text-2xl font-semibold tabular-nums text-warn-dark"
          }
        >
          {formatCountdown(seconds)}
        </span>
      )}
      <span
        className={
          compact
            ? "max-w-32 text-center text-xs text-ink-soft"
            : "text-sm text-ink-soft"
        }
      >
        {label}
      </span>
    </div>
  );
}
