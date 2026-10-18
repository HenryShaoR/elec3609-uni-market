import { useEffect, useState } from "react";
import { useSocket } from "./socket";

export function useOrderUpdates(number?: string) {
  const { subscribe, readyState } = useSocket();
  const [revision, setRevision] = useState(0);
  useEffect(
    () =>
      subscribe((event: { type?: string; order_number?: string }) => {
        if (
          event.type === "order_updated" &&
          (!number || event.order_number === number)
        ) {
          setRevision((value) => value + 1);
        }
      }),
    [number, subscribe],
  );
  // Opening/reopening the socket also fetches state changed while disconnected.
  return `${readyState}:${revision}`;
}

export const ORDER_STATUS_STYLES: Record<string, string> = {
  pending: "border-warn bg-warn-tint text-warn",
  under_review: "border-warn bg-warn-tint text-warn",
  paid: "border-brand bg-brand-tint text-brand-dark",
  completed: "border-brand bg-brand-tint text-brand-dark",
  cancelled: "border-flag/40 bg-flag-tint text-flag",
  expired: "border-ink-faint bg-ink-faint/15 text-ink-soft",
};

export const ORDER_BADGE =
  "inline-block min-w-[7.75rem] rounded-md border px-2 py-0.5 text-center text-xs font-semibold";

export function formatCountdown(seconds: number) {
  const safe = Math.max(0, Math.floor(seconds));
  const pad = (value: number) => String(value).padStart(2, "0");
  const days = Math.floor(safe / 86400);
  const hours = Math.floor((safe % 86400) / 3600);
  const minutes = Math.floor((safe % 3600) / 60);
  const remainingSeconds = safe % 60;
  const dayPart = days > 0 ? `${pad(days)}d ` : "";
  return `${dayPart}${pad(hours)}:${pad(minutes)}:${pad(remainingSeconds)}`;
}

export function useCountdown(deadline: string | null, running: boolean) {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!running || !deadline) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [running, deadline]);

  if (!deadline || !running) return 0;
  return Math.max(0, Math.floor((new Date(deadline).getTime() - now) / 1000));
}
