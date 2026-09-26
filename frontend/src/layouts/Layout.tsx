import { useEffect, useState } from "react";
import { Link, Outlet, useNavigate } from "react-router-dom";
import { Bell, Heart, ReceiptText, ShieldCheck } from "lucide-react";
import { BadgeProvider } from "../components/BadgeProvider.tsx";
import { useBadges } from "../lib/badges.ts";
import { Button } from "../components/Button.tsx";
import { Logo } from "../components/Logo.tsx";
import { api } from "../lib/api.ts";
import type { User } from "../lib/api.ts";

export function Layout() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true));
  }, []);

  async function signOut() {
    await api.logout().catch(() => undefined);
    navigate("/login", { replace: true });
  }

  return (
    <BadgeProvider active={user !== null}>
      <div className="min-h-dvh bg-paper flex flex-col">
        <header className="sticky top-0 z-10 animate-settle border-b border-line bg-paper">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
            <Link
              to="/products"
              className="transition-opacity duration-200 hover:opacity-70"
            >
              <Logo className="text-base" />
            </Link>

            <div className="flex items-center gap-2.5 text-sm">
              {loaded && user === null && (
                <>
                  <span className="hidden text-ink-soft sm:inline">Guest</span>
                  <Link to="/login">
                    <Button variant="ghost">Log in</Button>
                  </Link>
                </>
              )}
              {loaded && user !== null && (
                <>
                  <Link
                    to="/profile"
                    className="hidden max-w-36 truncate rounded-lg px-2 py-1 text-ink-soft transition-colors duration-200 hover:bg-surface hover:text-ink sm:block"
                  >
                    {user.display_name || user.username}
                  </Link>
                  <BadgeLinks isStaff={user.is_staff} />
                  <Button variant="ghost" onClick={signOut}>
                    Sign out
                  </Button>
                </>
              )}
            </div>
          </div>
        </header>
        <div className="flex-1">
          <Outlet context={{ user, loaded, setUser }} />
        </div>
      </div>
    </BadgeProvider>
  );
}

function BadgeLinks({ isStaff }: { isStaff: boolean }) {
  const { saved, unread, orders } = useBadges();

  return (
    <>
      {isStaff && (
        <IconLink to="/admin" label="Administration" hover="hover:text-flag">
          <ShieldCheck className="size-4.5" strokeWidth={1.8} aria-hidden />
        </IconLink>
      )}

      <IconLink
        to="/orders"
        label="Orders"
        count={orders}
        tone="bg-warn"
        hover="hover:text-warn"
      >
        <ReceiptText className="size-4.5" strokeWidth={1.8} aria-hidden />
      </IconLink>

      <IconLink
        to="/notifications"
        label="Notifications"
        count={unread}
        tone="bg-brand"
        hover="hover:text-brand-dark"
      >
        <Bell className="size-4.5" strokeWidth={1.8} aria-hidden />
      </IconLink>

      <IconLink
        to="/saved"
        label="Wishlist"
        count={saved}
        tone="bg-flag"
        hover="hover:text-flag"
      >
        <Heart className="size-4.5" strokeWidth={1.8} aria-hidden />
      </IconLink>
    </>
  );
}

function IconLink({
  to,
  label,
  count,
  tone,
  hover,
  children,
}: {
  to: string;
  label: string;
  count?: number;
  tone?: string;
  hover: string;
  children: React.ReactNode;
}) {
  return (
    <Link
      to={to}
      aria-label={
        count === undefined
          ? label
          : `${label}, ${count} ${count === 1 ? "item" : "items"}`
      }
      className={`relative grid size-9 place-items-center rounded-full border border-line bg-surface text-ink-soft transition-[color,border-color,transform] duration-200 ease-soft hover:-translate-y-0.5 hover:border-line-strong ${hover}`}
    >
      {children}
      {count !== undefined && count > 0 && (
        <span
          aria-hidden
          className={`absolute -top-1 -right-1 grid min-w-4.5 animate-pop place-items-center rounded-full px-1 text-[10px] font-semibold text-white [animation-duration:0.3s] ${tone}`}
        >
          {count > 99 ? "99+" : count}
        </span>
      )}
    </Link>
  );
}
