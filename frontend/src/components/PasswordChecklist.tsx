import type { PasswordRule } from "../lib/password";

interface Props {
  rules: PasswordRule[];
  value: string;
  showFailures: boolean;
}

export function PasswordChecklist({ rules, value, showFailures }: Props) {
  const met = rules.filter((rule) => rule.passed(value)).length;

  return (
    <div className="rounded-xl border border-line bg-paper px-3.5 py-3">
      <div className="mb-2 flex items-center justify-between">
        <p className="text-xs font-medium text-ink">Password must contain</p>
        <span className="text-[11px] tabular-nums text-ink-faint transition-colors duration-200">
          {met}/{rules.length}
        </span>
      </div>

      <div
        aria-hidden
        className="mb-2.5 h-1 overflow-hidden rounded-full bg-line"
      >
        <div
          className="h-full rounded-full bg-brand transition-[width] duration-500 ease-soft"
          style={{ width: `${(met / rules.length) * 100}%` }}
        />
      </div>

      <ul className="flex flex-col gap-1">
        {rules.map((rule) => {
          const passed = rule.passed(value);
          const failed = !passed && (showFailures || value.length > 0);
          return (
            <li
              key={rule.code}
              className={`flex items-center gap-2 text-xs transition-colors duration-300 ease-soft ${
                passed ? "text-ink" : failed ? "text-flag" : "text-ink-soft"
              }`}
            >
              <span
                aria-hidden
                className="relative grid w-3 place-items-center font-semibold"
              >
                <span
                  className={`transition-[opacity,transform] duration-300 ease-soft ${
                    passed ? "scale-100 opacity-100" : "scale-50 opacity-0"
                  }`}
                >
                  ✓
                </span>
                <span
                  className={`absolute transition-[opacity,transform] duration-300 ease-soft ${
                    passed ? "scale-50 opacity-0" : "scale-100 opacity-100"
                  }`}
                >
                  {failed ? "✕" : "·"}
                </span>
              </span>
              {rule.label}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
