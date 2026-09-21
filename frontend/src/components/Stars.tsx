export function Stars({ score, className = 'size-3.5' }: { score: number; className?: string }) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-hidden>
      {[1, 2, 3, 4, 5].map((position) => {
        const fill = Math.min(Math.max(score - position + 1, 0), 1)
        return (
          <span key={position} className={`relative block ${className}`}>
            <Star className="absolute inset-0 text-line-strong" filled />
            <span
              className="absolute inset-0 overflow-hidden"
              style={{ width: `${fill * 100}%` }}
            >
              <Star className={`${className} text-brand`} filled />
            </span>
          </span>
        )
      })}
    </span>
  )
}

function Star({ className, filled }: { className: string; filled?: boolean }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill={filled ? 'currentColor' : 'none'}>
      <path d="m12 2.6 2.9 5.9 6.5.9-4.7 4.6 1.1 6.4-5.8-3-5.8 3 1.1-6.4L2.6 9.4l6.5-.9z" />
    </svg>
  )
}
