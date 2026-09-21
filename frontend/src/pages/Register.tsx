import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../components/Alert";

import { Button } from "../components/Button";
import { Field, PasswordField } from "../components/Field";
import { CodeInput } from "../components/CodeInput";
import { PasswordChecklist } from "../components/PasswordChecklist";
import { ApiError, api } from "../lib/api";
import type { FieldErrors, RegisterResponse } from "../lib/api";
import { passwordRules } from "../lib/password";
import { CheckCircle2 } from "lucide-react";

const EMPTY = {
  display_name: "",
  username: "",
  email: "",
  password: "",
  confirm_password: "",
};

type Form = typeof EMPTY;
type Availability = {
  state: "idle" | "checking" | "free" | "taken";
  suggestion?: string;
};
type UsernameCheck = { value: string; available: boolean; suggestion?: string };

const DEFAULT_MIN_LENGTH = 8;
const DEBOUNCE_MS = 450;
const MIN_USERNAME_LENGTH = 3;
const RESEND_COOLDOWN = 45;

export function Register() {
  const [form, setForm] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [summary, setSummary] = useState<string | null>(null);

  const [stage, setStage] = useState<"form" | "code">("form");
  const [code, setCode] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [result, setResult] = useState<RegisterResponse | null>(null);

  const [cooldown, setCooldown] = useState(0);

  const [minLength, setMinLength] = useState(DEFAULT_MIN_LENGTH);
  const [check, setCheck] = useState<UsernameCheck | null>(null);

  const summaryRef = useRef<HTMLDivElement>(null);
  const rules = useMemo(() => passwordRules(minLength), [minLength]);

  useEffect(() => {
    let live = true;
    api
      .passwordPolicy()
      .then((policy) => {
        if (!live) return;
        setMinLength(policy.min_length);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const timer = setTimeout(() => setCooldown((seconds) => seconds - 1), 1000);
    return () => clearTimeout(timer);
  }, [cooldown]);

  const typedUsername = form.username.trim();

  useEffect(() => {
    if (typedUsername.length < MIN_USERNAME_LENGTH) return;

    const controller = new AbortController();
    const timer = setTimeout(() => {
      api
        .availability({ username: typedUsername }, controller.signal)
        .then((body) => {
          if (body.username)
            setCheck({ ...body.username, value: typedUsername });
        })
        .catch(() => undefined);
    }, DEBOUNCE_MS);

    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [typedUsername]);

  const username: Availability =
    typedUsername.length < MIN_USERNAME_LENGTH
      ? { state: "idle" }
      : check?.value !== typedUsername
        ? { state: "checking" }
        : check.available
          ? { state: "free" }
          : { state: "taken", suggestion: check.suggestion };

  const update =
    (key: keyof Form) => (event: React.ChangeEvent<HTMLInputElement>) => {
      setForm((current) => ({ ...current, [key]: event.target.value }));
      setErrors((current) => {
        if (!current[key]) return current;
        const rest = { ...current };
        delete rest[key];
        return rest;
      });
    };

  const confirmMismatch =
    submitted &&
    form.confirm_password.length > 0 &&
    form.password !== form.confirm_password;

  async function handleSendCode(event?: React.FormEvent) {
    event?.preventDefault();
    setSubmitted(true);
    setSummary(null);
    setErrors({});

    if (confirmMismatch) {
      return; // Don't proceed if passwords mismatch
    }

    setSubmitting(true);

    try {
      await api.sendVerificationCode(form.email.trim());
      setCooldown(RESEND_COOLDOWN);
      setCode("");
      setStage("code");
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        setSummary(
          error.fieldCount > 0
            ? `${error.fieldCount} ${error.fieldCount === 1 ? "field needs" : "fields need"} attention before your account can be created.`
            : error.message,
        );
        requestAnimationFrame(() => summaryRef.current?.focus());
      } else {
        setSummary("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRegister(enteredCode: string) {
    if (enteredCode.length !== 6) return;
    setSummary(null);
    setErrors({});
    setSubmitting(true);

    try {
      const response = await api.register({
        username: form.username.trim(),
        email: form.email.trim(),
        code: enteredCode,
        password: form.password,
        confirm_password: form.confirm_password,
        display_name: form.display_name.trim(),
      });
      setResult(response);
    } catch (error) {
      if (error instanceof ApiError) {
        setErrors(error.fields);
        if (error.fields.code) {
          setSummary(error.fields.code[0]);
        } else {
          setSummary(
            error.fieldCount > 0
              ? `${error.fieldCount} ${error.fieldCount === 1 ? "field needs" : "fields need"} attention before your account can be created.`
              : error.message,
          );
        }
        setCode("");
      } else {
        setSummary("Something went wrong. Please try again.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  if (result) {
    return (
      <div className="stagger flex flex-col gap-5">
        <div>
          <span
            aria-hidden
            className="mb-5 grid size-11 animate-pop place-items-center rounded-full bg-brand-tint text-brand"
          >
            <CheckCircle2 className="size-5" />
          </span>
          <h2 className="text-2xl font-semibold tracking-tight text-ink">
            Account created
          </h2>
          <p className="mt-2 text-sm leading-relaxed text-ink-soft">
            Welcome,{" "}
            <b className="font-medium text-ink">{result.user.username}</b>! Your
            account has been verified and created successfully.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Link to="/login">
            <Button type="button">Log in to continue</Button>
          </Link>
        </div>
      </div>
    );
  }

  return (
    <>
      <header className="mb-7">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          {stage === "form" ? "Create your account" : "Verify your email"}
        </h2>
        <p className="mt-1.5 text-sm text-ink-soft">
          {stage === "form"
            ? "Students only. Takes about a minute."
            : "We sent a 6-digit code to your inbox. It expires in 10 minutes."}
        </p>
      </header>

      {summary && (
        <div ref={summaryRef} tabIndex={-1} className="mb-5 outline-none">
          <Alert tone="error">{summary}</Alert>
        </div>
      )}

      {stage === "form" ? (
        <form
          onSubmit={handleSendCode}
          noValidate
          className="stagger flex flex-col gap-4"
        >
          <Field
            label="Display name"
            status={<span className="text-xs text-ink-faint">Optional</span>}
            name="display_name"
            autoComplete="name"
            placeholder="How other students see you"
            value={form.display_name}
            onChange={update("display_name")}
            errors={errors.display_name}
          />

          <Field
            label="Username"
            name="username"
            autoComplete="username"
            placeholder=""
            value={form.username}
            onChange={update("username")}
            errors={errors.username}
            status={<UsernameStatus availability={username} />}
            hint={
              username.state === "taken" && username.suggestion
                ? `Taken. ${username.suggestion} is free.`
                : "Letters, numbers, dots, underscores and hyphens."
            }
          />

          <Field
            label="Educational email"
            name="email"
            type="email"
            inputMode="email"
            autoComplete="email"
            placeholder="example@uni.example.edu"
            value={form.email}
            onChange={update("email")}
            errors={errors.email}
            hint={
              <>
                Must be a university address ending with{" "}
                <b className="font-medium text-ink">.edu</b>. We send a
                verification link there.
              </>
            }
          />

          <PasswordField
            label="Password"
            name="password"
            autoComplete="new-password"
            value={form.password}
            onChange={update("password")}
            errors={errors.password}
            note={
              <div className="mt-1">
                <PasswordChecklist
                  rules={rules}
                  value={form.password}
                  showFailures={submitted}
                />
              </div>
            }
          />

          <PasswordField
            label="Confirm password"
            name="confirm_password"
            autoComplete="new-password"
            value={form.confirm_password}
            onChange={update("confirm_password")}
            errors={
              errors.confirm_password ??
              (confirmMismatch ? ["Passwords do not match."] : undefined)
            }
          />

          <Button type="submit" full loading={submitting} className="mt-2">
            {submitting ? "Sending verification code…" : "Create account"}
          </Button>

          <p className="text-center text-sm text-ink-soft">
            Already have an account?{" "}
            <Link
              to="/login"
              className="font-medium text-ink underline decoration-line-strong underline-offset-4
              transition-colors duration-200 hover:decoration-brand"
            >
              Log in
            </Link>
          </p>
        </form>
      ) : (
        <div className="flex flex-col gap-5">
          <div className="flex animate-settle items-center justify-between gap-3 rounded-xl border border-line bg-surface px-3.5 py-2.5">
            <span className="truncate text-sm text-ink-soft">
              Sent to{" "}
              <b className="font-medium text-ink">{form.email.trim()}</b>
            </span>
            <button
              type="button"
              onClick={() => {
                setStage("form");
                setSummary(null);
              }}
              className="shrink-0 text-xs font-medium text-ink-soft underline-offset-2 transition-colors duration-150 hover:text-ink hover:underline cursor-pointer"
            >
              Change
            </button>
          </div>

          <CodeInput
            value={code}
            onChange={setCode}
            onComplete={handleRegister}
            invalid={Boolean(summary)}
            disabled={submitting}
            autoFocus
          />

          <Button
            type="button"
            full
            loading={submitting}
            disabled={code.length !== 6}
            onClick={() => handleRegister(code)}
          >
            {submitting ? "Creating account…" : "Verify and create account"}
          </Button>

          <div className="flex items-center justify-between gap-3 text-sm">
            <button
              type="button"
              onClick={() => handleSendCode()}
              disabled={cooldown > 0 || submitting}
              className={`font-medium text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:text-ink disabled:cursor-not-allowed disabled:opacity-55 disabled:hover:text-ink-soft ${cooldown > 0 ? "" : "cursor-pointer"}`}
            >
              {cooldown > 0 ? `Resend in ${cooldown}s` : "Resend code"}
            </button>
            <button
              type="button"
              onClick={() => {
                setStage("form");
                setSummary(null);
              }}
              className="font-medium text-ink underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:decoration-brand cursor-pointer"
            >
              Back to form
            </button>
          </div>
        </div>
      )}
    </>
  );
}

function UsernameStatus({ availability }: { availability: Availability }) {
  if (availability.state === "checking") {
    return <span className="text-xs text-ink-faint">Checking…</span>;
  }
  if (availability.state === "free") {
    return <span className="text-xs font-medium text-brand">Available</span>;
  }
  if (availability.state === "taken") {
    return <span className="text-xs font-medium text-flag">Taken</span>;
  }
  return null;
}
