import type { ReactNode } from "react";

type Tone = "error" | "success" | "info" | "warn" | "pending";

const tones: Record<Tone, { wrap: string; tag?: string }> = {
  error: {
    wrap: "border-flag/30 bg-flag-tint text-ink",
  },
  success: {
    wrap: "border-brand/30 bg-brand-tint text-ink",
  },
  info: {
    wrap: "border-line bg-surface text-ink",
  },
  warn: {
    wrap: "border-warn/30 bg-warn-tint text-ink",
  },
  pending: {
    wrap: "border-dashed border-line-strong bg-paper text-ink-soft",
    tag: "Coming later",
  },
};

export function Alert({ tone, children }: { tone: Tone; children: ReactNode }) {
  const style = tones[tone];
  return (
    <div
      role={tone === "error" ? "alert" : "status"}
      className={`flex animate-settle items-start gap-3 rounded-2xl border px-4 py-3 text-sm ${style.wrap}`}
    >
      {style.tag && (
        <span className="mt-0.5 shrink-0 rounded-md bg-ink-faint px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-surface uppercase">
          {style.tag}
        </span>
      )}
      <div className="leading-relaxed">{children}</div>
    </div>
  );
}
