import type { PasswordRule } from '../lib/password'

interface Props {
  rules: PasswordRule[]
  value: string
  showFailures: boolean
}

export function PasswordChecklist({ rules, value, showFailures }: Props) {
  const met = rules.filter((rule) => rule.passed(value)).length

  return (
    <div className="rounded-xl border border-line bg-paper px-3.5 py-3">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-xs font-medium text-ink">Password must contain</p>
        <span className="text-[11px] tabular-nums text-ink-faint">
          {met}/{rules.length}
        </span>
      </div>

      <div
        aria-hidden
        className="mb-2.5 h-1 overflow-hidden rounded-full bg-line"
      >
        <div
          className="h-full rounded-full bg-relay transition-[width] duration-300"
          style={{ width: `${(met / rules.length) * 100}%` }}
        />
      </div>

      <ul className="flex flex-col gap-1">
        {rules.map((rule) => {
          const passed = rule.passed(value)
          const failed = !passed && (showFailures || value.length > 0)
          return (
            <li
              key={rule.code}
              className={`flex items-center gap-2 text-xs ${
                passed ? 'text-ink' : failed ? 'text-flag' : 'text-ink-soft'
              }`}
            >
              <span aria-hidden className="w-3 text-center font-semibold">
                {passed ? '✓' : failed ? '✕' : '·'}
              </span>
              {rule.label}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
