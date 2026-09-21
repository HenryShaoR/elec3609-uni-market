import type { ReactNode } from 'react'

type Tone = 'error' | 'success' | 'info' | 'pending'

const tones: Record<Tone, { wrap: string; tag: string; label: string }> = {
  error: {
    wrap: 'border-flag/30 bg-flag-tint text-ink',
    tag: 'bg-flag text-white',
    label: 'Error',
  },
  success: {
    wrap: 'border-brand/30 bg-brand-tint text-ink',
    tag: 'bg-brand text-white',
    label: 'Success',
  },
  info: {
    wrap: 'border-line bg-surface text-ink',
    tag: 'bg-ink-soft text-surface',
    label: 'Info',
  },
  pending: {
    wrap: 'border-dashed border-line-strong bg-paper text-ink-soft',
    tag: 'bg-ink-faint text-surface',
    label: 'Coming later',
  },
}

export function Alert({ tone, children }: { tone: Tone; children: ReactNode }) {
  const style = tones[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`flex animate-settle items-start gap-3 rounded-2xl border px-4 py-3 text-sm ${style.wrap}`}
    >
      <span
        className={`mt-0.5 shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${style.tag}`}
      >
        {style.label}
      </span>
      <div className="leading-relaxed">{children}</div>
    </div>
  )
}
