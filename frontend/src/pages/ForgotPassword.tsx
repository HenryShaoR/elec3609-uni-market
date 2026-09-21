import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Alert } from "../components/Alert";

import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { ApiError, api } from "../lib/api";
import type { FieldErrors } from "../lib/api";
import { OtpVerification } from "../components/OtpVerification";
import { useDocumentTitle } from "../lib/navigation";

export function ForgotPassword() {
  useDocumentTitle("Forgot password");

  const navigate = useNavigate();

  const [stage, setStage] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [problem, setProblem] = useState<string | null>(null);
  const [sending, setSending] = useState(false);

  async function sendCode(event?: React.FormEvent) {
    event?.preventDefault();
    setErrors({});
    setProblem(null);
    setSending(true);

    try {
      await api.sendOtp(email.trim(), "password_reset");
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

  function handleVerified(ticket: string) {
    navigate("/reset-password", {
      replace: true,
      state: { ticket: ticket, email: email.trim() },
    });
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
        <OtpVerification
          email={email}
          purpose="password_reset"
          onVerified={handleVerified}
          onChangeEmail={() => {
            setStage("email");
            setProblem(null);
          }}
        />
      )}
    </>
  );
}
