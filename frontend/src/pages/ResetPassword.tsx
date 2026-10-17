import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Alert } from "../components/Alert";

import { Button } from "../components/Button";
import { PasswordCheck } from "../components/PasswordCheck";
import { ApiError, api } from "../lib/api";
import type { FieldErrors } from "../lib/api";
import { useDocumentTitle } from "../lib/navigation";

interface ResetState {
  ticket?: string;
  email?: string;
}

export function ResetPassword() {
  useDocumentTitle("Choose a new password");

  const navigate = useNavigate();
  const state = (useLocation().state ?? {}) as ResetState;

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [submitted, setSubmitted] = useState(false);
  const [saving, setSaving] = useState(false);
  if (!state.ticket) {
    return (
      <>
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          This reset link is no longer active
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink-soft">
          Reset sessions are short-lived and cannot be reopened. Ask for a new
          code to try again.
        </p>
        <Link
          to="/forgot-password"
          className="mt-6 inline-block text-sm font-medium text-brand-dark underline underline-offset-4"
        >
          Send a new code
        </Link>
      </>
    );
  }

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    setProblem(null);
    setErrors({});
    setSaving(true);

    try {
      await api.confirmPasswordReset({
        ticket: state.ticket!,
        password,
        confirm_password: confirm,
      });
      navigate("/login?reset=1", { replace: true });
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        if (error.fields.ticket) setProblem(error.fields.ticket[0]);
        else if (error.fieldCount === 0) setProblem(error.message);
      } else {
        setProblem("Something went wrong. Please try again.");
      }
    } finally {
      setSaving(false);
    }
  }

  return (
    <>
      <header className="mb-7">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Choose a new password
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">
          {state.email ? (
            <>
              For <b className="font-medium text-ink">{state.email}</b>. Signing
              in anywhere else will need the new password.
            </>
          ) : (
            "Signing in anywhere else will need the new password."
          )}
        </p>
      </header>

      {problem && (
        <div className="mb-5">
          <Alert tone="error">{problem}</Alert>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="stagger flex flex-col gap-4"
      >
        <PasswordCheck
          password={password}
          confirmation={confirm}
          onPasswordChange={(event) => setPassword(event.target.value)}
          onConfirmationChange={(event) => setConfirm(event.target.value)}
          errors={errors}
          submitted={submitted}
          passwordLabel="New password"
          confirmationLabel="Confirm new password"
          autoFocus
        />

        <Button type="submit" full loading={saving} className="mt-1">
          {saving ? "Saving…" : "Update password"}
        </Button>
      </form>
    </>
  );
}
