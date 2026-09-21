import { Link, useParams } from "react-router-dom";
import { AppHeader } from "../components/AppHeader";
import { Button } from "../components/Button";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import type { User } from "../lib/api";

export function ProductDetail() {
  const { id } = useParams();
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true));
  }, []);

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={loaded} />

      <main className="mx-auto flex max-w-3xl flex-col items-center px-5 py-20 text-center sm:px-8">
        <span
          aria-hidden
          className="mb-6 grid size-12 animate-pop place-items-center rounded-2xl border border-line bg-surface text-ink-faint"
        >
          <svg
            viewBox="0 0 24 24"
            className="size-6"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.7"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <rect x="3" y="4" width="18" height="16" rx="2" />
            <path d="m3 15 5-4 4 3 3-2 6 4" />
            <circle cx="8.5" cy="8.5" r="1.5" />
          </svg>
        </span>

        <h1 className="animate-rise text-2xl font-semibold tracking-tight text-ink">
          This page is not live yet
        </h1>
        <p className="mt-3 max-w-md animate-rise text-sm leading-relaxed text-ink-soft [animation-delay:0.06s]">
          The product detail page is still being built. Listing #{id} exists —
          browsing, searching and filtering all work in the meantime.
        </p>

        <div className="mt-8 flex animate-rise flex-wrap justify-center gap-3 [animation-delay:0.12s]">
          <Link to="/products">
            <Button>Back to browse</Button>
          </Link>
        </div>
      </main>
    </div>
  );
}
