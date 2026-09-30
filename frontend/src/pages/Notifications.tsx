import { useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { Notification, User } from "../lib/api";
import { useBadges } from "../lib/badges";
import { loginPath, useDocumentTitle } from "../lib/navigation";

function since(iso: string) {
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  const units: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, "second"],
    [3600, "minute"],
    [86400, "hour"],
    [604800, "day"],
  ];
  const formatter = new Intl.RelativeTimeFormat("en-AU", { numeric: "auto" });
  if (seconds < 60) return formatter.format(-seconds, "second");
  for (let index = 1; index < units.length; index += 1) {
    if (seconds < units[index][0]) {
      return formatter.format(
        -Math.floor(seconds / units[index - 1][0]),
        units[index][1],
      );
    }
  }
  return formatter.format(-Math.floor(seconds / 604800), "week");
}

function notificationTarget(row: Notification): string {
  if (row.kind.startsWith("order_")) {
    const combined = `${row.title} ${row.body}`;
    const match = combined.match(/\bUM-[2-9A-Z]{8}\b/);
    if (match) {
      return `/orders/${match[0]}`;
    }
    return "/orders";
  }
  if (row.kind === "ticket_resolved") {
    if (row.title.toLowerCase().startsWith("report")) {
      return "/reports";
    }
    return row.product_id ? `/products/${row.product_id}` : "/profile";
  }
  if (row.kind === "high_risk_listing") {
    return row.product_id ? `/products/${row.product_id}` : "/orders";
  }
  return row.product_id ? `/products/${row.product_id}` : "/products";
}

export function Notifications() {
  const navigate = useNavigate();
  const { setUnread } = useBadges();

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useDocumentTitle("Notifications");
  const [rows, setRows] = useState<Notification[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (authLoaded && user === null) {
      navigate(loginPath(window.location.pathname), { replace: true });
    }
  }, [authLoaded, user, navigate]);

  useEffect(() => {
    api
      .notifications()
      .then((body) => {
        setRows(body);
        setUnread(body.filter((row) => !row.is_read).length);
      })
      .catch((error) => {
        setRows([]);
        if (error instanceof ApiError && error.status !== 403)
          setProblem(error.message);
      });
  }, [setUnread]);

  const all = rows ?? [];
  const unread = all.filter((row) => !row.is_read).length;
  const visible = unreadOnly ? all.filter((row) => !row.is_read) : all;

  function readOne(row: Notification) {
    if (row.is_read) return;
    setRows((current) =>
      (current ?? []).map((item) =>
        item.id === row.id ? { ...item, is_read: true } : item,
      ),
    );
    setUnread(Math.max(0, unread - 1));
    api.markNotificationRead(row.id).catch(() => undefined);
  }

  async function markAllRead() {
    setBusy(true);
    try {
      await api.markNotificationsRead();
      setRows((current) =>
        (current ?? []).map((row) =>
          row.is_read ? row : { ...row, is_read: true },
        ),
      );
      setUnread(0);
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.message
          : "Could not mark them as read.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <main className="mx-auto flex max-w-3xl flex-col gap-5 px-5 py-8 sm:px-8">
        <BackLink fallback="/products" />

        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Notifications
          </h1>
          {rows !== null && all.length > 0 && (
            <div className="flex items-center gap-2">
              <div
                role="group"
                aria-label="Filter notifications"
                className="flex rounded-lg border border-line bg-surface p-0.5 text-xs"
              >
                {[
                  { key: false, label: `All ${all.length}` },
                  { key: true, label: `Unread ${unread}` },
                ].map((tab) => (
                  <button
                    key={String(tab.key)}
                    type="button"
                    aria-pressed={unreadOnly === tab.key}
                    onClick={() => setUnreadOnly(tab.key)}
                    className={`cursor-pointer rounded-md px-2.5 py-1 font-medium tabular-nums transition-[background-color,color] duration-200 ease-soft ${
                      unreadOnly === tab.key
                        ? "bg-brand-tint text-brand-dark"
                        : "text-ink-soft hover:text-ink"
                    }`}
                  >
                    {tab.label}
                  </button>
                ))}
              </div>
              <Button
                variant="ghost"
                loading={busy}
                disabled={unread === 0}
                onClick={markAllRead}
              >
                Mark all read
              </Button>
            </div>
          )}
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {rows === null ? (
          <div className="flex flex-col gap-2">
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                key={index}
                className="h-20 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </div>
        ) : all.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              Nothing yet
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              You will hear from us when something on your wishlist gets
              reserved or sold.
            </p>
            <Link to="/products" className="mt-5 inline-block">
              <Button>Browse listings</Button>
            </Link>
          </div>
        ) : visible.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-12 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              You are all caught up
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              Nothing unread right now.
            </p>
            <button
              type="button"
              onClick={() => setUnreadOnly(false)}
              className="mt-4 cursor-pointer text-xs font-medium text-ink-soft underline decoration-line-strong underline-offset-4 transition-colors duration-200 hover:text-ink"
            >
              Show all {all.length}
            </button>
          </div>
        ) : (
          <ul className="stagger flex flex-col gap-2">
            {visible.map((row) => (
              <li key={row.id}>
                <Link
                  to={notificationTarget(row)}
                  onClick={() => readOne(row)}
                  className={`flex items-start gap-3 rounded-2xl border bg-surface p-4
                    transition-[border-color,transform] duration-200 ease-soft
                    hover:-translate-y-0.5 hover:border-line-strong ${
                      row.is_read ? "border-line" : "border-brand/40"
                    }`}
                >
                  <span
                    aria-hidden
                    className={`mt-1.5 size-2 shrink-0 rounded-full ${
                      row.is_read ? "bg-line-strong" : "bg-brand"
                    }`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium tracking-tight text-ink">
                      {row.title}
                    </span>
                    {row.body && (
                      <span className="mt-0.5 block text-xs leading-relaxed text-ink-soft">
                        {row.body}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-xs whitespace-nowrap text-ink-faint">
                    {since(row.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </main>
    </>
  );
}
