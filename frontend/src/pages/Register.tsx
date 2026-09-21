import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../components/Alert";
import { AuthLayout } from "../layouts/AuthLayout.tsx";
import { Button } from "../components/Button";
import { Field, PasswordField } from "../components/Field";
import { PasswordChecklist } from "../components/PasswordChecklist";
import { ApiError, api } from "../lib/api";
import type { FieldErrors, RegisterResponse } from "../lib/api";
import { passwordRules } from "../lib/password";
import { RegistrationSuccess } from "./RegistrationSuccess";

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

export function Register() {
  const [form, setForm] = useState<Form>(EMPTY);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [summary, setSummary] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const [result, setResult] = useState<RegisterResponse | null>(null);

  const [minLength, setMinLength] = useState(DEFAULT_MIN_LENGTH);
  const [suffixes, setSuffixes] = useState<string[]>([]);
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
        setSuffixes(policy.allowed_email_suffixes);
      })
      .catch(() => undefined);
    return () => {
      live = false;
    };
  }, []);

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

  async function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    setSubmitted(true);
    setSummary(null);
    setErrors({});
    setSubmitting(true);

    try {
      const response = await api.register({
        username: form.username.trim(),
        email: form.email.trim(),
        password: form.password,
        confirm_password: form.confirm_password,
        display_name: form.display_name.trim(),
      });
      setResult(response);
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

  if (result) {
    return (
      <AuthLayout>
        <RegistrationSuccess result={result} />
      </AuthLayout>
    );
  }

  const suffixHint = suffixes.length ? suffixes.join(" or ") : "edu.au";

  return (
    <AuthLayout>
      <header className="mb-7">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Create your account
        </h2>
        <p className="mt-1.5 text-sm text-ink-soft">
          Students only. Takes about a minute.
        </p>
      </header>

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
          placeholder="example@uni.example.edu.au"
          value={form.email}
          onChange={update("email")}
          errors={errors.email}
          hint={
            <>
              Must be a university address ending in{" "}
              <b className="font-medium text-ink">{suffixHint}</b>. We send a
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
          {submitting ? "Creating account…" : "Create account"}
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
    </AuthLayout>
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
