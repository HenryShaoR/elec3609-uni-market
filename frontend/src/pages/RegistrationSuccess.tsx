import { useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../components/Alert";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { RegisterResponse } from "../lib/api";

export function RegistrationSuccess({ result }: { result: RegisterResponse }) {
  const [resending, setResending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  async function resend() {
    setResending(true);
    setNotice(null);
    try {
      const body = await api.resendVerification(result.user.email);
      setNotice(body.detail);
    } catch (error) {
      setNotice(
        error instanceof ApiError
          ? error.message
          : "Could not resend right now.",
      );
    } finally {
      setResending(false);
    }
  }

  return (
    <div className="stagger flex flex-col gap-5">
      <div>
        <span
          aria-hidden
          className="mb-5 grid size-11 animate-pop place-items-center rounded-full bg-brand-tint text-brand"
        >
          <svg
            viewBox="0 0 24 24"
            className="size-5"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="m3 7 9 6 9-6" />
            <rect x="3" y="5" width="18" height="14" rx="2" />
          </svg>
        </span>
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Check your inbox
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink-soft">
          We sent a verification link to{" "}
          <b className="font-medium text-ink">{result.user.email}</b>. Open it
          to activate your account.
        </p>
      </div>

      <Alert tone="info">
        Your account stays <b className="font-medium">unverified</b> until you
        open that link, and an unverified account cannot list or buy.
      </Alert>

      {notice && <Alert tone="success">{notice}</Alert>}

      <div className="flex flex-wrap items-center gap-3">
        <Button variant="ghost" onClick={resend} loading={resending}>
          Resend email
        </Button>
        <Link
          to="/login"
          className="text-sm font-medium text-ink-soft underline decoration-line-strong underline-offset-4 hover:text-ink"
        >
          Go to log in
        </Link>
      </div>
    </div>
  );
}
