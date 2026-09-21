import { useEffect, useState } from "react";
import { Link, Outlet, useNavigate } from "react-router-dom";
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
                <span className="hidden text-ink-soft sm:inline">
                  Browsing as guest
                </span>
                <Link to="/login">
                  <Button variant="ghost">Log in</Button>
                </Link>
              </>
            )}
            {loaded && user !== null && (
              <>
                <span className="hidden text-ink-soft sm:inline">
                  {user.display_name || user.username}
                </span>
                <Button variant="ghost" onClick={signOut}>
                  Sign out
                </Button>
              </>
            )}
          </div>
        </div>
      </header>
      <Outlet context={{ user, loaded }} />
    </div>
  );
}
