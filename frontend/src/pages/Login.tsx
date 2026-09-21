import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Alert } from "../components/Alert";

import { Button } from "../components/Button";
import { Field, PasswordField } from "../components/Field";
import { ApiError, api } from "../lib/api";
import type { FieldErrors } from "../lib/api";
import { safeNext, useDocumentTitle } from "../lib/navigation";

export function Login() {
  useDocumentTitle("Log in");

  const [params] = useSearchParams();
  const navigate = useNavigate();
  const next = safeNext(params.get("next"));

  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [summary, setSummary] = useState<string | null>(null);
  const [locked, setLocked] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const summaryRef = useRef<HTMLDivElement>(null);
  const justVerified = params.get("verified") === "1";
  const justReset = params.get("reset") === "1";

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSummary(null);
    setErrors({});
    setSubmitting(true);

    try {
      const { user } = await api.login({
        identifier: identifier.trim(),
        password,
      });
      navigate(
        next ??
          (user.is_email_verified ? "/products" : "/products?unverified=1"),
        {
          replace: true,
        },
      );
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        setSummary(error.message);
        setLocked(error.status === 429);
        requestAnimationFrame(() => summaryRef.current?.focus());
      } else {
        setSummary("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <header className="mb-7">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Log in to UniMarket
        </h2>
        <p className="mt-1.5 text-sm text-ink-soft">Welcome back.</p>
      </header>

      {justVerified && !summary && (
        <div className="mb-5">
          <Alert tone="success">
            Your account is verified. Log in to continue.
          </Alert>
        </div>
      )}

      {justReset && !summary && (
        <div className="mb-5">
          <Alert tone="success">
            Password updated. Log in with your new password.
          </Alert>
        </div>
      )}

      {summary && (
        <div ref={summaryRef} tabIndex={-1} className="mb-5 outline-none">
          <Alert tone="error">{summary}</Alert>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        noValidate
        className="stagger flex flex-col gap-4"
      >
        <Field
          label="Email or username"
          name="identifier"
          autoComplete="username"
          autoFocus
          placeholder="example@uni.example.edu.au"
          value={identifier}
          onChange={(event) => setIdentifier(event.target.value)}
          errors={errors.identifier}
        />

        <PasswordField
          label="Password"
          name="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          errors={errors.password}
        />

        <Button
          type="submit"
          full
          loading={submitting}
          disabled={locked}
          className="mt-2"
        >
          {submitting ? "Signing in…" : "Log in"}
        </Button>

        <div className="flex items-center justify-between gap-3 text-sm">
          <Link
            to="/forgot-password"
            className="font-medium text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:text-ink"
          >
            Forgot password?
          </Link>
          <Link
            to="/register"
            className="font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:decoration-brand"
          >
            Create an account
          </Link>
        </div>
      </form>

      <div className="my-6 flex items-center gap-3">
        <span className="h-px flex-1 bg-line" />
        <span className="text-xs text-ink-faint">or</span>
        <span className="h-px flex-1 bg-line" />
      </div>

      <Link to="/products">
        <Button variant="ghost" full>
          Continue as guest
        </Button>
      </Link>
    </>
  );
}
