import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert } from "../components/Alert";

import { Button } from "../components/Button";
import { CodeInput } from "../components/CodeInput";
import { Field } from "../components/Field";
import { ApiError, api } from "../lib/api";
import type { FieldErrors } from "../lib/api";
import { useDocumentTitle } from "../lib/navigation";

const RESEND_COOLDOWN = 45;

export function ForgotPassword() {
  useDocumentTitle("Forgot password");

  const navigate = useNavigate();

  const [stage, setStage] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [checking, setChecking] = useState(false);
  const [cooldown, setCooldown] = useState(0);

  const lastTried = useRef<string>("");

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((seconds) => seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  async function sendCode(event?: React.FormEvent) {
    event?.preventDefault();
    setErrors({});
    setProblem(null);
    setSending(true);

    try {
      const body = await api.requestPasswordReset(email.trim());
      setNotice(body.detail);
      setCooldown(RESEND_COOLDOWN);
      setCode("");
      lastTried.current = "";
      setStage("code");
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        if (error.fieldCount === 0) setProblem(error.message);
      } else {
        setProblem("Something went wrong. Please try again.");
      }
    } finally {
      setSending(false);
    }
  }

  async function submitCode(entered: string) {
    if (entered.length !== 6 || entered === lastTried.current) return;
    lastTried.current = entered;
    setProblem(null);
    setChecking(true);

    try {
      const body = await api.verifyPasswordResetCode(email.trim(), entered);
      navigate("/reset-password", {
        replace: true,
        state: { ticket: body.ticket, email: email.trim() },
      });
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.message
          : "Could not check that code.",
      );
      setCode("");
    } finally {
      setChecking(false);
    }
  }

  return (
    <>
      <header className="mb-7">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          {stage === "email" ? "Forgot your password?" : "Enter your code"}
        </h2>
        <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">
          {stage === "email"
            ? "Enter your university email and we will send you a 6-digit code."
            : "We sent a 6-digit code to your inbox. It expires in 10 minutes."}
        </p>
      </header>

      {problem && (
        <div className="mb-5">
          <Alert tone="error">{problem}</Alert>
        </div>
      )}

      {stage === "email" ? (
        <form
          onSubmit={sendCode}
          noValidate
          className="stagger flex flex-col gap-4"
        >
          <Field
            label="Educational email"
            name="email"
            type="email"
            inputMode="email"
            autoComplete="email"
            autoFocus
            placeholder="you@sydney.edu.au"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            errors={errors.email}
          />
          <Button type="submit" full loading={sending} className="mt-1">
            {sending ? "Sending code…" : "Send code"}
          </Button>
          <p className="text-center text-sm text-ink-soft">
            Remembered it?{" "}
            <Link
              to="/login"
              className="font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:decoration-brand"
            >
              Back to log in
            </Link>
          </p>
        </form>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="flex animate-settle items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3.5 py-2.5">
            <span className="truncate text-sm text-ink-soft">
              Sent to <b className="font-medium text-ink">{email.trim()}</b>
            </span>
            <button
              type="button"
              onClick={() => {
                setStage("email");
                setProblem(null);
                setNotice(null);
              }}
              className="shrink-0 text-xs font-medium text-ink-soft underline-offset-2 transition-colors duration-150 hover:text-ink hover:underline cursor-pointer"
            >
              Change
            </button>
          </div>

          <CodeInput
            value={code}
            onChange={setCode}
            onComplete={submitCode}
            invalid={Boolean(problem)}
            disabled={checking}
            autoFocus
          />

          <Button
            type="button"
            full
            loading={checking}
            disabled={code.length !== 6}
            onClick={() => submitCode(code)}
          >
            {checking ? "Checking…" : "Verify code"}
          </Button>

          {notice && (
            <p className="text-xs leading-relaxed text-ink-faint">{notice}</p>
          )}

          <div className="flex items-center justify-between gap-3 text-sm">
            <button
              type="button"
              onClick={() => sendCode()}
              disabled={cooldown > 0 || sending}
              className={`font-medium text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:text-ink disabled:cursor-not-allowed disabled:opacity-55 disabled:hover:text-ink-soft ${cooldown > 0 ? "" : "cursor-pointer"}`}
            >
              {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
            </button>
            <Link
              to="/login"
              className="font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:decoration-brand"
            >
              Back to log in
            </Link>
          </div>
        </div>
      )}
    </>
  );
}
