import { useEffect } from 'react'
import { createPortal } from 'react-dom'
import { Link } from 'react-router-dom'

interface Props {
  message: string
  actionLabel?: string
  actionTo?: string
  onClose: () => void
  duration?: number
}

export function Toast({ message, actionLabel, actionTo, onClose, duration = 9000 }: Props) {
  useEffect(() => {
    const id = window.setTimeout(onClose, duration)
    return () => window.clearTimeout(id)
  }, [onClose, duration])

  return createPortal(
    <div
      className="pointer-events-none fixed inset-x-0 top-0 z-30 flex justify-center px-4"
      style={{ paddingTop: 'calc(env(safe-area-inset-top, 0px) + 5.25rem)' }}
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
          <svg
            viewBox="0 0 24 24"
            className="size-4"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          >
            <path d="M12 8v5" />
            <path d="M12 16.5h.01" />
          </svg>
        </span>

        <p className="min-w-0 flex-1 text-sm leading-relaxed text-ink">{message}</p>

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
          <svg
            viewBox="0 0 24 24"
            aria-hidden
            className="size-4"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
          >
            <path d="M6 6l12 12M18 6L6 18" />
          </svg>
        </button>
      </div>
    </div>,
    document.body,
  )
}
