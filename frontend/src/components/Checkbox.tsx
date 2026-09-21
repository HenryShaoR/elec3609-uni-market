interface Props {
  checked: boolean
  onChange: (checked: boolean) => void
  label: string
  indeterminate?: boolean
}

export function Checkbox({ checked, onChange, label, indeterminate = false }: Props) {
  const on = checked || indeterminate
  return (
    <label className="inline-flex cursor-pointer items-center gap-2">
      <input
        type="checkbox"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
        className="peer sr-only"
      />
      <span
        aria-hidden
        className={`grid size-5 shrink-0 place-items-center rounded-md border
          transition-[background-color,border-color,transform] duration-200 ease-soft
          peer-focus-visible:shadow-[0_0_0_3px_var(--color-brand-tint)]
          ${on ? 'border-brand bg-brand text-white' : 'border-line-strong bg-surface text-transparent'}`}
      >
        <svg viewBox="0 0 24 24" className="size-3.5" fill="none" stroke="currentColor"
          strokeWidth="3" strokeLinecap="round" strokeLinejoin="round">
          {indeterminate && !checked ? <path d="M6 12h12" /> : <path d="m20 6-11 11-5-5" />}
        </svg>
      </span>
      <span className="sr-only">{label}</span>
    </label>
  )
}
