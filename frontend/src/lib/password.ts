const SPECIAL = /[!@#$%^&*()_+\-=[\]{};:'",.<>/?\\|`~]/;

export interface PasswordRule {
  code: string;
  label: string;
  passed: (value: string) => boolean;
}

export function passwordRules(minLength: number): PasswordRule[] {
  return [
    {
      code: "length",
      label: `at least ${minLength} characters`,
      passed: (value) => value.length >= minLength,
    },
    {
      code: "upper",
      label: "at least one uppercase letter",
      passed: (v) => /[A-Z]/.test(v),
    },
    {
      code: "lower",
      label: "at least one lowercase letter",
      passed: (v) => /[a-z]/.test(v),
    },
    {
      code: "digit",
      label: "at least one number",
      passed: (v) => /[0-9]/.test(v),
    },
    {
      code: "special",
      label: "at least one special character",
      passed: (v) => SPECIAL.test(v),
    },
  ];
}

export function passwordStrength(value: string, minLength: number) {
  const rules = passwordRules(minLength);
  const met = rules.filter((rule) => rule.passed(value)).length;
  return { met, total: rules.length, rules };
}
