import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { Stars } from "../components/Stars";
import { ApiError, api } from "../lib/api";
import type { Profile as ProfileData, User } from "../lib/api";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import { memberFor } from "../lib/profile";

export function Profile() {
  const navigate = useNavigate();
  const { user, loaded, setUser } = useOutletContext<{
    user: User | null;
    loaded: boolean;
    setUser: (next: User) => void;
  }>();

  useDocumentTitle("Your profile");

  const [profile, setProfile] = useState<ProfileData | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const nameInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (editing) nameInput.current?.focus();
  }, [editing]);

  useEffect(() => {
    if (loaded && user === null) {
      navigate(loginPath(window.location.pathname), { replace: true });
    }
  }, [loaded, user, navigate]);

  useEffect(() => {
    const controller = new AbortController();
    api
      .profile(controller.signal)
      .then(setProfile)
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status !== 403)
          setProblem(error.message);
      });
    return () => controller.abort();
  }, []);

  async function saveName() {
    setBusy(true);
    setProblem(null);
    try {
      const next = await api.updateProfile({ display_name: draft.trim() });
      setProfile(next);
      setUser(next.user);
      setEditing(false);
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.message
          : "Could not save your display name.",
      );
    } finally {
      setBusy(false);
    }
  }

  const me = profile?.user ?? user;
  const initial = (me?.display_name || me?.username || "?")
    .charAt(0)
    .toUpperCase();

  return (
    <>
      <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
        <BackLink />
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Your profile
          </h1>
          {me !== null && (
            <Link to="/orders?tab=products">
              <Button variant="ghost">View my products</Button>
            </Link>
          )}
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {profile === null || me === null ? (
          <>
            <div className="h-28 animate-pulse rounded-2xl border border-line bg-surface" />
            <div className="h-56 animate-pulse rounded-2xl border border-line bg-surface" />
          </>
        ) : (
          <>
            <section className="flex animate-rise items-center gap-4 rounded-2xl border border-line bg-surface p-5">
              <span
                aria-hidden
                className="grid size-14 shrink-0 place-items-center rounded-full bg-brand-tint text-xl font-semibold text-brand-dark"
              >
                {initial}
              </span>
              <div className="flex min-w-0 flex-col gap-1">
                <span className="truncate text-lg font-semibold tracking-tight text-ink">
                  {me.display_name || me.username}
                </span>
                <span className="text-sm text-ink-soft">@{me.username}</span>
                {profile.rating_average === null ? (
                  <span className="text-xs leading-relaxed text-ink-faint">
                    No ratings yet — buyers can rate you once a sale completes.
                  </span>
                ) : (
                  <span className="flex flex-wrap items-center gap-2 text-sm">
                    <Stars score={profile.rating_average} />
                    <span className="font-medium text-ink">
                      {profile.rating_average} / 5
                    </span>
                    <span className="text-ink-faint">
                      · {profile.rating_count}{" "}
                      {profile.rating_count === 1 ? "rating" : "ratings"}
                    </span>
                  </span>
                )}
              </div>
            </section>

            <dl className="animate-rise divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface text-sm">
              <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                <dt className="shrink-0 text-ink-soft">Display name</dt>
                <dd className="flex min-w-0 flex-1 items-center justify-end gap-2">
                  <span
                    className={`truncate font-medium text-ink transition-opacity duration-200 ease-soft ${
                      editing ? "opacity-0" : "opacity-100 delay-150"
                    }`}
                  >
                    {me.display_name || "\u2014"}
                  </span>

                  <div
                    className={`relative h-9 shrink-0 overflow-hidden transition-[width] duration-250 ease-swift ${
                      editing ? "w-[10rem] sm:w-[14rem]" : "w-0"
                    }`}
                  >
                    <input
                      ref={nameInput}
                      value={draft}
                      maxLength={60}
                      onChange={(event) => setDraft(event.target.value)}
                      placeholder={me.username}
                      aria-label="Display name"
                      tabIndex={editing ? 0 : -1}
                      className="absolute inset-y-0 right-0 w-[10rem] rounded-lg border border-line bg-paper px-2.5 text-sm text-ink transition-[border-color,box-shadow] duration-200 focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none sm:w-[14rem]"
                    />
                  </div>

                  <div
                    className={`relative h-[2.625rem] shrink-0 transition-[width] duration-250 ease-swift ${
                      editing ? "w-[9.5rem]" : "w-[3.75rem]"
                    }`}
                  >
                    <div
                      className={`absolute inset-y-0 right-0 flex items-center whitespace-nowrap transition-opacity duration-200 ease-soft ${
                        editing
                          ? "pointer-events-none opacity-0"
                          : "opacity-100 delay-150"
                      }`}
                    >
                      <Button
                        variant="ghost"
                        tabIndex={editing ? -1 : 0}
                        onClick={() => {
                          setDraft(me.display_name);
                          setEditing(true);
                        }}
                      >
                        Edit
                      </Button>
                    </div>

                    <div
                      className={`absolute inset-y-0 right-0 flex items-center gap-2 whitespace-nowrap transition-opacity duration-200 ease-soft ${
                        editing
                          ? "opacity-100 delay-150"
                          : "pointer-events-none opacity-0"
                      }`}
                    >
                      <Button
                        variant="ghost"
                        tabIndex={editing ? 0 : -1}
                        onClick={() => setEditing(false)}
                        disabled={busy}
                      >
                        Cancel
                      </Button>
                      <Button
                        loading={busy}
                        tabIndex={editing ? 0 : -1}
                        onClick={saveName}
                      >
                        Save
                      </Button>
                    </div>
                  </div>
                </dd>
              </div>

              <Row label="Username">@{me.username}</Row>
              <Row label="Educational email">
                <span className="flex items-center gap-2">
                  {me.email}
                  <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[11px] font-semibold text-brand-dark">
                    Verified
                  </span>
                </span>
              </Row>
              <Row label="Member for">{memberFor(profile.date_joined)}</Row>
              <Row label="Items sold">{profile.sold_count}</Row>
              <Row label="Can trade">{me.can_trade ? "Yes" : "Suspended"}</Row>
              <Row label="Reports you sent">
                <Link
                  to="/reports"
                  className="font-medium text-brand-dark underline underline-offset-4 transition-opacity duration-200 hover:opacity-70"
                >
                  View
                </Link>
              </Row>
            </dl>
          </>
        )}
      </main>
    </>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-3">
      <dt className="shrink-0 text-ink-soft">{label}</dt>
      <dd className="text-right font-medium text-ink">{children}</dd>
    </div>
  );
}
