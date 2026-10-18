import type { Order } from "../lib/api";
import { formatCountdown, useCountdown } from "../lib/orders";
import { formatDateTime } from "../lib/product";

export function OrderCompletionTimer({ order }: { order: Order }) {
  const remaining = useCountdown(
    order.completion_due_at,
    order.status === "paid",
  );
  if (!["paid", "under_review"].includes(order.status)) return null;
  if (order.status === "under_review") {
    return (
      <p className="text-xs text-warn">
        Completion paused while tickets are unresolved.
        {order.completion_seconds_remaining !== null &&
          ` ${formatCountdown(order.completion_seconds_remaining)} remaining.`}
      </p>
    );
  }
  if (!order.completion_due_at) {
    return (
      <p className="text-xs text-ink-soft">
        Automatic completion unavailable for this historical order. The buyer
        can confirm receipt.
      </p>
    );
  }
  return (
    <p className="text-xs text-ink-soft">
      {remaining > 0
        ? `Automatic completion in ${formatCountdown(remaining)} · ${formatDateTime(order.completion_due_at)}`
        : "Automatic completion is due; awaiting server processing."}
    </p>
  );
}
