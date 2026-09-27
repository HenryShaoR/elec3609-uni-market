import { useEffect } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { TriangleAlert, CircleX, CheckCircle, Info, X } from "lucide-react";

export type Tone = "warn" | "error" | "success" | "info";

const TONE_STYLES: Record<
  Tone,
  { border: string; bg: string; text: string; Icon: React.ElementType }
> = {
  warn: {
    border: "border-warn/40",
    bg: "bg-warn-tint",
    text: "text-warn",
    Icon: TriangleAlert,
  },
  error: {
    border: "border-flag/40",
    bg: "bg-flag-tint",
    text: "text-flag",
    Icon: CircleX,
  },
  success: {
    border: "border-brand/40",
    bg: "bg-brand-tint",
    text: "text-brand",
    Icon: CheckCircle,
  },
  info: {
    border: "border-line",
    bg: "bg-surface",
    text: "text-ink",
    Icon: Info,
  },
};

interface Props {
  message: string;
  tone?: Tone;
  actionLabel?: string;
  actionTo?: string;
  onClose: () => void;
  duration?: number;
}

export function Toast({
  message,
  tone = "warn",
  actionLabel,
  actionTo,
  onClose,
  duration = 9000,
}: Props) {
  useEffect(() => {
    const id = window.setTimeout(onClose, duration);
    return () => window.clearTimeout(id);
  }, [onClose, duration]);

  const style = TONE_STYLES[tone];
  const Icon = style.Icon;

  return createPortal(
    <div
      className="pointer-events-none fixed bottom-0 left-0 z-30 flex justify-start px-4"
      style={{
        paddingBottom: "calc(env(safe-area-inset-bottom, 0px) + 1.5rem)",
      }}
    >
      <div
        role="alert"
        className={`pointer-events-auto flex w-full max-w-sm animate-rise flex-wrap items-center
          gap-x-3 gap-y-2 rounded-2xl border ${style.border} ${style.bg} px-4 py-3
          shadow-[0_18px_40px_-20px_rgb(0_0_0/0.45)]`}
      >
        <span
          aria-hidden
          className={`grid size-7 shrink-0 place-items-center rounded-full bg-surface ${style.text}`}
        >
          <Icon className="size-4" strokeWidth={2} />
        </span>

        <p className="min-w-0 flex-1 text-sm leading-relaxed text-ink">
          {message}
        </p>

        {actionLabel && actionTo && (
          <Link
            to={actionTo}
            className="shrink-0 rounded-lg border border-line bg-paper px-3 py-1.5 text-sm
              font-medium text-ink transition-[border-color,transform] duration-200 ease-soft
              hover:-translate-y-px hover:border-line-strong"
          >
            {actionLabel}
          </Link>
        )}

        <button
          type="button"
          onClick={onClose}
          aria-label="Dismiss"
          className="shrink-0 rounded-lg p-1.5 text-ink-faint transition-colors duration-200
            hover:bg-paper hover:text-ink"
        >
          <X className="size-4" strokeWidth={2} aria-hidden />
        </button>
      </div>
    </div>,
    document.body,
  );
}
