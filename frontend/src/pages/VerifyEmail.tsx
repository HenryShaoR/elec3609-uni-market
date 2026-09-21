import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert } from "../components/Alert";
import { AuthLayout } from "../layouts/AuthLayout.tsx";
import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { ApiError, api } from "../lib/api";
import type { VerifyResponse } from "../lib/api";

type Status =
  | { kind: "missing" }
  | { kind: "working" }
  | { kind: "done"; body: VerifyResponse }
  | { kind: "failed"; message: string; reason?: string; email?: string };

export function VerifyEmail() {
  const [params] = useSearchParams();
  const token = params.get("token");
  const [status, setStatus] = useState<Status>(
    token ? { kind: "working" } : { kind: "missing" },
  );
  const attempted = useRef<string | null>(null);

  useEffect(() => {
    if (!token || attempted.current === token) return;
    attempted.current = token;

    api
      .verifyEmail(token)
      .then((body) => setStatus({ kind: "done", body }))
      .catch((error) => {
        if (error instanceof ApiError) {
          setStatus({
            kind: "failed",
            message: error.message,
            reason: error.fields.reason?.[0],
            email: error.fields.email?.[0],
          });
        } else {
          setStatus({ kind: "failed", message: "Could not verify right now." });
        }
      });
  }, [token]);

  return (
    <AuthLayout>
      {status.kind === "working" && (
        <Centered
          title="Verifying your account…"
          body="This only takes a moment."
          spinner
        />
      )}

      {status.kind === "missing" && (
        <Centered
          title="Nothing to verify"
          body="This page needs the link from your verification email."
          action={
            <Link
              to="/register"
              className="text-sm font-medium text-brand underline underline-offset-4"
            >
              Back to sign up
            </Link>
          }
        />
      )}

      {status.kind === "done" && <Verified body={status.body} />}

      {status.kind === "failed" && <Failed {...status} />}
    </AuthLayout>
  );
}

function Centered({
  title,
  body,
  spinner,
  action,
}: {
  title: string;
  body: string;
  spinner?: boolean;
  action?: React.ReactNode;
}) {
  return (
    <div className="stagger flex flex-col gap-3">
      {spinner && (
        <span
          aria-hidden
          className="size-6 animate-spin rounded-full border-2 border-line border-t-brand"
        />
      )}
      <h2 className="text-2xl font-semibold tracking-tight text-ink">
        {title}
      </h2>
      <p className="text-sm leading-relaxed text-ink-soft">{body}</p>
      {action}
    </div>
  );
}

function Verified({ body }: { body: VerifyResponse }) {
  return (
    <div className="stagger flex flex-col gap-5">
      <span
        aria-hidden
        className="grid size-11 animate-pop place-items-center rounded-full bg-brand-tint text-brand"
      >
        <svg
          viewBox="0 0 24 24"
          className="size-5"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path className="check-draw" d="m20 6-11 11-5-5" />
        </svg>
      </span>

      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          You're verified
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink-soft">
          {body.detail}
        </p>
      </div>

      {body.user && (
        <dl className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface text-sm">
          <Row label="Username" value={body.user.username} />
          <Row label="Educational email" value={body.user.email} verified />
        </dl>
      )}

      <Link to="/login?verified=1">
        <Button full>Continue to log in</Button>
      </Link>
    </div>
  );
}

function Row({
  label,
  value,
  verified,
}: {
  label: string;
  value: string;
  verified?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-4 px-4 py-3 transition-colors duration-200 hover:bg-paper">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="flex items-center gap-2 font-medium text-ink">
        {value}
        {verified && (
          <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[11px] font-semibold text-brand-dark">
            Verified
          </span>
        )}
      </dd>
    </div>
  );
}

function Failed({
  message,
  reason,
  email,
}: {
  message: string;
  reason?: string;
  email?: string;
}) {
  const [address, setAddress] = useState(email ?? "");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState<string | null>(null);

  const expired = reason === "expired" || reason === "used";

  async function resend(event: React.FormEvent) {
    event.preventDefault();
    setSending(true);
    setSent(null);
    try {
      const body = await api.resendVerification(address);
      setSent(body.detail);
    } catch (error) {
      setSent(
        error instanceof ApiError
          ? error.message
          : "Could not resend right now.",
      );
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="stagger flex flex-col gap-5">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          {expired ? "This link has expired" : "This link is not valid"}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-ink-soft">{message}</p>
      </div>

      <form onSubmit={resend} className="flex flex-col gap-3">
        <Field
          label="Educational email"
          type="email"
          inputMode="email"
          autoComplete="email"
          required
          placeholder="you@sydney.edu.au"
          value={address}
          onChange={(event) => setAddress(event.target.value)}
          hint="We'll send a fresh link if this address has an unverified account."
        />
        <Button type="submit" loading={sending} full>
          Send a new link
        </Button>
      </form>

      {sent && <Alert tone="success">{sent}</Alert>}

      <Link
        to="/register"
        className="text-sm font-medium text-ink-soft underline decoration-line-strong underline-offset-4 hover:text-ink"
      >
        Create a different account
      </Link>
    </div>
  );
}
