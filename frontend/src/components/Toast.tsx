import { useEffect } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { TriangleAlert, X } from "lucide-react";

interface Props {
  message: string;
  actionLabel?: string;
  actionTo?: string;
  onClose: () => void;
  duration?: number;
}

export function Toast({
  message,
  actionLabel,
  actionTo,
  onClose,
  duration = 9000,
}: Props) {
  useEffect(() => {
    const id = window.setTimeout(onClose, duration);
    return () => window.clearTimeout(id);
  }, [onClose, duration]);

  return createPortal(
    <div
      className="pointer-events-none fixed inset-x-0 top-0 z-30 flex justify-center px-4"
      style={{ paddingTop: "calc(env(safe-area-inset-top, 0px) + 5.25rem)" }}
    >
      <div
        role="alert"
        className="pointer-events-auto flex w-full max-w-lg animate-drop flex-wrap items-center
          gap-x-3 gap-y-2 rounded-2xl border border-warn/40 bg-surface px-4 py-3
          shadow-[0_18px_40px_-20px_rgb(0_0_0/0.45)]"
      >
        <span
          aria-hidden
          className="grid size-7 shrink-0 place-items-center rounded-full bg-warn-tint text-warn"
        >
          <TriangleAlert className="size-4" strokeWidth={2} />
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
