import { Suspense, useEffect, useState } from "react";
import { RouteFallback } from "../components/RouteFallback";
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Flag,
  LayoutDashboard,
  LogOut,
  Package,
  ShieldCheck,
  Store,
  Users,
} from "lucide-react";
import { Logo } from "../components/Logo";
import { api } from "../lib/api";
import type { User } from "../lib/api";
import { loginPath } from "../lib/navigation";

const SECTIONS = [
  { to: "/admin", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/admin/reports", label: "Reports", icon: Flag, end: false },
  { to: "/admin/users", label: "Users", icon: Users, end: false },
  { to: "/admin/listings", label: "Products", icon: Package, end: false },
];

export function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true));
  }, []);

  useEffect(() => {
    if (!loaded) return;
    if (user === null) {
      navigate(loginPath(location.pathname), { replace: true });
    } else if (!user.is_staff) {
      navigate("/products", { replace: true });
    }
  }, [loaded, user, navigate, location.pathname]);

  async function signOut() {
    await api.logout().catch(() => undefined);
    navigate("/login", { replace: true });
  }

  if (!loaded || user === null || !user.is_staff) return null;

  const item =
    "flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm " +
    "transition-colors duration-200";

  return (
    <div className="min-h-dvh bg-paper">
      <aside className="border-b border-line bg-surface lg:fixed lg:inset-y-0 lg:left-0 lg:z-10 lg:flex lg:w-60 lg:flex-col lg:border-r lg:border-b-0">
        <div className="flex items-center gap-2 px-5 py-4">
          <Logo />
          <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[11px] font-semibold tracking-wide text-brand-dark uppercase">
            Admin
          </span>

          <span className="ml-auto flex items-center gap-1 lg:hidden">
            <Link
              to="/products"
              aria-label="Marketplace"
              title="Marketplace"
              className="grid size-10 cursor-pointer place-items-center rounded-lg text-ink-soft transition-colors duration-200 hover:bg-paper hover:text-ink"
            >
              <Store className="size-4.5" strokeWidth={1.8} aria-hidden />
            </Link>
            <button
              type="button"
              onClick={signOut}
              aria-label="Sign out"
              title="Sign out"
              className="grid size-10 cursor-pointer place-items-center rounded-lg text-ink-soft transition-colors duration-200 hover:bg-paper hover:text-flag"
            >
              <LogOut className="size-4.5" strokeWidth={1.8} aria-hidden />
            </button>
          </span>
        </div>

        <nav
          aria-label="Administration"
          className="flex gap-1 overflow-x-auto px-3 pb-3 lg:flex-col lg:overflow-visible"
        >
          {SECTIONS.map(({ to, label, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `${item} font-medium ${
                  isActive
                    ? "bg-brand-tint text-brand-dark"
                    : "text-ink-soft hover:bg-paper hover:text-ink"
                }`
              }
            >
              <Icon className="size-4 shrink-0" strokeWidth={1.8} aria-hidden />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="hidden px-3 pb-4 lg:mt-auto lg:block">
          <div className="border-t border-line pt-3">
            <Link
              to="/products"
              className={`${item} text-ink-soft hover:bg-paper hover:text-ink`}
            >
              <Store
                className="size-4 shrink-0"
                strokeWidth={1.8}
                aria-hidden
              />
              Marketplace
            </Link>
            <button
              type="button"
              onClick={signOut}
              className={`${item} w-full cursor-pointer text-left text-ink-soft hover:bg-paper hover:text-flag`}
            >
              <LogOut
                className="size-4 shrink-0"
                strokeWidth={1.8}
                aria-hidden
              />
              Sign out
            </button>
          </div>
          <p className="mt-2 flex items-center gap-2 px-3 text-xs text-ink-faint">
            <ShieldCheck className="size-3.5 shrink-0" aria-hidden />
            <span className="truncate">
              {user.display_name || user.username}
            </span>
          </p>
        </div>
      </aside>

      <div className="min-w-0 lg:pl-60">
        <Suspense fallback={<RouteFallback />}>
          <Outlet context={{ user }} />
        </Suspense>
      </div>
    </div>
  );
}
