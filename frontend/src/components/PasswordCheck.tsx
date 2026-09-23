import { useEffect, useMemo, useState } from "react";
import type { ChangeEventHandler } from "react";
import { api } from "../lib/api";
import { passwordRules } from "../lib/password";
import { PasswordField } from "./Field";
import { PasswordChecklist } from "./PasswordChecklist";

interface Props {
  password: string;
  confirmation: string;
  onPasswordChange: ChangeEventHandler<HTMLInputElement>;
  onConfirmationChange: ChangeEventHandler<HTMLInputElement>;
  errors?: { password?: string[]; confirm_password?: string[] };
  submitted: boolean;
  passwordLabel?: string;
  confirmationLabel?: string;
  autoFocus?: boolean;
}

export function PasswordCheck({
  password,
  confirmation,
  onPasswordChange,
  onConfirmationChange,
  errors = {},
  submitted,
  passwordLabel = "Password",
  confirmationLabel = "Confirm password",
  autoFocus,
}: Props) {
  const [minLength, setMinLength] = useState(8);
  const rules = useMemo(() => passwordRules(minLength), [minLength]);

  useEffect(() => {
    let live = true;
    api
      .passwordPolicy()
      .then((policy) => {
        if (live) setMinLength(policy.min_length);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  const mismatch = submitted && password !== confirmation;

  return (
    <>
      <PasswordField
        label={passwordLabel}
        name="password"
        autoComplete="new-password"
        autoFocus={autoFocus}
        value={password}
        onChange={onPasswordChange}
        errors={errors.password}
        note={
          <div className="mt-1">
            <PasswordChecklist
              rules={rules}
              value={password}
              showFailures={submitted}
            />
          </div>
        }
      />
      <PasswordField
        label={confirmationLabel}
        name="confirm_password"
        autoComplete="new-password"
        value={confirmation}
        onChange={onConfirmationChange}
        errors={
          errors.confirm_password ??
          (mismatch ? ["Passwords do not match."] : undefined)
        }
      />
    </>
  );
}
