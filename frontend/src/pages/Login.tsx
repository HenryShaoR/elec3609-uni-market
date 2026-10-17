import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ShieldCheck } from "lucide-react";
import { Alert } from "../components/Alert";
import { Button } from "../components/Button";
import { CodeInput } from "../components/CodeInput";
import { Field, PasswordField } from "../components/Field";
import { ApiError, api } from "../lib/api";
import type { FieldErrors, LoginPayload } from "../lib/api";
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

  // MFA modal state
  const [mfaModalOpen, setMfaModalOpen] = useState(false);
  const [totpCode, setTotpCode] = useState("");
  const [mfaError, setMfaError] = useState<string | null>(null);
  const [mfaSubmitting, setMfaSubmitting] = useState(false);

  const summaryRef = useRef<HTMLDivElement>(null);
  const justVerified = params.get("verified") === "1";
  const justReset = params.get("reset") === "1";

  async function handleSubmit(inputCode?: string) {
    const code = inputCode ? inputCode.trim() : totpCode.trim();

    if (mfaModalOpen) {
      console.log(totpCode);
      if (code.length !== 6) {
        setMfaError("Please enter a valid 6-digit authentication code.");
        return;
      }
      setMfaError(null);
      setMfaSubmitting(true);
    } else {
      setSummary(null);
      setErrors({});
      setSubmitting(true);
    }

    try {
      const payload: LoginPayload = {
        identifier: identifier.trim(),
        password,
      };

      if (code) {
        payload.totp = code;
      }

      const res = await api.login(payload);

      if (res.user) {
        if (mfaModalOpen) setMfaModalOpen(false);
        if (res.user.is_staff) {
          navigate("/admin", { replace: true });
        } else {
          navigate(next ?? "/products", { replace: true });
        }
        return;
      }

      if (res.mfa_enabled) {
        setTotpCode("");
        setMfaError(null);
        setMfaModalOpen(true);
      }
    } catch (error) {
      if (mfaModalOpen) {
        if (error instanceof ApiError) {
          setMfaError(
            error.fields.totp?.[0] ||
              error.fields.totp_code?.[0] ||
              error.message,
          );
        } else {
          setMfaError(
            "Verification failed. Please check your code and try again.",
          );
        }
      } else {
        if (error instanceof ApiError) {
          setErrors(error.fields);
          setSummary(error.message);
          setLocked(error.status === 429);
          requestAnimationFrame(() => summaryRef.current?.focus());
        } else {
          setSummary("Something went wrong. Please try again.");
        }
      }
    } finally {
      if (mfaModalOpen) {
        setMfaSubmitting(false);
      } else {
        setSubmitting(false);
      }
    }
  }

  return (
    <div className="relative">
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

      <div
        className="stagger flex flex-col gap-4"
        onKeyDown={(event) => {
          if (event.key === "Enter" && !submitting && !locked) {
            handleSubmit();
          }
        }}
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
          type="button"
          onClick={() => handleSubmit()}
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
      </div>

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

      {mfaModalOpen && (
        <div className="absolute -inset-2 sm:-inset-4 z-20 flex items-center justify-center rounded-3xl bg-paper/90 p-2 sm:p-4 backdrop-blur-xs">
          <div className="w-full max-w-sm animate-rise rounded-2xl border border-line bg-paper p-6 shadow-xl">
            <div className="flex items-start gap-3">
              <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand-tint text-brand-dark">
                <ShieldCheck className="size-5" />
              </div>
              <div className="flex flex-col gap-0.5">
                <h3 className="text-lg font-semibold tracking-tight text-ink">
                  Two-Factor Authentication
                </h3>
                <p className="text-xs text-ink-soft">
                  Enter the 6-digit code from your authenticator app to complete
                  sign in.
                </p>
              </div>
            </div>

            {mfaError && (
              <div className="mt-4">
                <Alert tone="error">{mfaError}</Alert>
              </div>
            )}

            <div className="mt-5 flex flex-col gap-3">
              <div className="w-full py-1">
                <CodeInput
                  value={totpCode}
                  onChange={(val) => {
                    setTotpCode(val);
                    setMfaError(null);
                  }}
                  onComplete={(val) => handleSubmit(val)}
                  invalid={Boolean(mfaError)}
                  disabled={mfaSubmitting}
                  autoFocus
                />
              </div>
              <p className="text-center text-xs text-ink-faint">
                Enter the code from your authenticator app.
              </p>
            </div>

            <div className="mt-6 flex items-center justify-end gap-3 border-t border-line/60 pt-4">
              <Button
                variant="ghost"
                type="button"
                onClick={() => {
                  setMfaModalOpen(false);
                  setTotpCode("");
                  setMfaError(null);
                }}
                disabled={mfaSubmitting}
              >
                Cancel
              </Button>
              <Button
                type="button"
                onClick={() => handleSubmit()}
                loading={mfaSubmitting}
                disabled={totpCode.trim().length !== 6}
              >
                Verify & Log in
              </Button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
