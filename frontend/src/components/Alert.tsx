import type { ReactNode } from "react";

type Tone = "error" | "success" | "info" | "warn" | "pending";

const tones: Record<Tone, { wrap: string }> = {
  error: {
    wrap: "border-flag/30 bg-flag-tint text-ink border-l-6",
  },
  success: {
    wrap: "border-brand/30 bg-brand-tint text-ink border-l-6",
  },
  info: {
    wrap: "border-line bg-surface text-ink border-l-6",
  },
  warn: {
    wrap: "border-warn/30 bg-warn-tint text-ink border-l-6",
  },
  pending: {
    wrap: "border-dashed border-line-strong bg-paper text-ink-soft",
  },
};

export function Alert({ tone, children }: { tone: Tone; children: ReactNode }) {
  const style = tones[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex animate-settle items-start gap-3 rounded-2xl border px-4 py-3 text-sm ${style.wrap}`}
    >
      <div className="leading-relaxed">{children}</div>
    </div>
  );
}
