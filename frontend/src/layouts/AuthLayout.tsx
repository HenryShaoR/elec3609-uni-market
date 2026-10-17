import { Suspense } from "react";
import { Outlet, Link } from "react-router-dom";
import { RouteFallback } from "../components/RouteFallback";
import { Logo } from "../components/Logo.tsx";

const POINTS = [
  "Verified students only — every account is tied to a university address.",
  "List what you no longer need in under a minute.",
  "Meet on campus or arrange delivery. Your call.",
];

export function AuthLayout() {
  return (
    <div className="min-h-dvh lg:h-dvh lg:overflow-hidden lg:grid lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <aside className="relative flex flex-col justify-between overflow-hidden bg-ink px-6 py-8 text-paper sm:px-10 lg:py-12">
        <div
          aria-hidden
          className="pointer-events-none absolute -right-24 -top-24 size-72 animate-pop rounded-full bg-brand/25 blur-3xl [animation-duration:1.2s]"
        />
        <Link to="/">
          <Logo className="relative animate-settle text-lg text-paper" />
        </Link>

        <div className="stagger relative hidden lg:block">
          <h1 className="max-w-md text-4xl leading-[1.1] font-semibold tracking-tight [animation-delay:0.08s]">
            Pass it on to the next student.
          </h1>
          <p className="mt-4 max-w-sm text-sm leading-relaxed text-paper/70">
            UniMarket is the second-hand marketplace for your campus. Textbooks,
            desks, bikes, kettles — whatever got you through the year, someone
            else needs next.
          </p>
          <ul className="mt-8 flex max-w-sm flex-col gap-3">
            {POINTS.map((point) => (
              <li
                key={point}
                className="flex items-start gap-3 text-sm text-paper/70"
              >
                <span
                  aria-hidden
                  className="mt-1.5 size-1.5 shrink-0 rounded-full bg-brand"
                />
                {point}
              </li>
            ))}
          </ul>
        </div>

        <div />
      </aside>

      <main className="flex items-start justify-center px-5 py-10 sm:px-8 lg:items-center lg:py-12 lg:overflow-y-auto lg:h-full">
        <div className="w-full max-w-115 animate-rise">
          <Suspense fallback={<RouteFallback />}>
            <Outlet />
          </Suspense>
        </div>
      </main>
    </div>
  );
}
