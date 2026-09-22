import { useState, useEffect, useRef } from "react";
import { CodeInput } from "./CodeInput";
import { Button } from "./Button";
import { Alert } from "./Alert";
import { ApiError, api } from "../lib/api";

interface OtpVerificationProps {
  email: string;
  purpose: "registration" | "password_reset";
  onVerified: (ticket: string) => void;
  onChangeEmail: () => void;
}

const RESEND_COOLDOWN = 45;

export function OtpVerification({
  email,
  purpose,
  onVerified,
  onChangeEmail,
}: OtpVerificationProps) {
  const [code, setCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [summary, setSummary] = useState<string | null>(null);
  const [cooldown, setCooldown] = useState(RESEND_COOLDOWN);

  const summaryRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((seconds) => seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  async function handleVerify(enteredCode: string) {
    if (enteredCode.length !== 6) return;
    setSummary(null);
    setSubmitting(true);

    try {
      const response = await api.verifyOtp(email.trim(), purpose, enteredCode);
      onVerified(response.ticket);
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.fields.code) {
          setSummary(error.fields.code[0]);
        } else {
          setSummary(error.message);
        }
        setCode("");
        requestAnimationFrame(() => summaryRef.current?.focus());
      } else {
        setSummary("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleResend() {
    setSummary(null);
    setSubmitting(true);

    try {
      await api.sendOtp(email.trim(), purpose);
      setCooldown(RESEND_COOLDOWN);
      setCode("");
    } catch (error) {
      if (error instanceof ApiError) {
        setSummary(error.message);
      } else {
        setSummary("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex flex-col gap-5">
      {summary && (
        <div ref={summaryRef} tabIndex={-1} className="outline-none">
          <Alert tone="error">{summary}</Alert>
        </div>
      )}

      <div className="flex animate-settle items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3.5 py-2.5">
        <span className="truncate text-sm text-ink-soft">
          Sent to <b className="font-medium text-ink">{email.trim()}</b>
        </span>
        <button
          type="button"
          onClick={onChangeEmail}
          className="shrink-0 cursor-pointer text-xs font-medium text-ink-soft underline-offset-2 transition-colors duration-150 hover:text-ink hover:underline"
        >
          Change
        </button>
      </div>

      <CodeInput
        value={code}
        onChange={setCode}
        onComplete={handleVerify}
        invalid={Boolean(summary)}
        disabled={submitting}
        autoFocus
      />

      <Button
        type="button"
        full
        loading={submitting}
        disabled={code.length !== 6}
        onClick={() => handleVerify(code)}
      >
        {submitting ? "Verifying…" : "Verify code"}
      </Button>

      <div className="flex items-center justify-between gap-3 text-sm">
        <button
          type="button"
          onClick={handleResend}
          disabled={cooldown > 0 || submitting}
          className={`font-medium text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:text-ink disabled:cursor-not-allowed disabled:opacity-55 disabled:hover:text-ink-soft ${cooldown > 0 ? "" : "cursor-pointer"}`}
        >
          {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
        </button>
        <button
          type="button"
          onClick={onChangeEmail}
          className="cursor-pointer font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:decoration-brand"
        >
          Back
        </button>
      </div>
    </div>
  );
}
