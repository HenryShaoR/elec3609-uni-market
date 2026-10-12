import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { api } from "../../lib/api";
import type { AdminOverview } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import { formatDate, formatMoney } from "../../lib/product";
import { AdminHeading } from "./AdminHeading";

export function Overview() {
  useDocumentTitle("Overview · Admin");

  const [data, setData] = useState<AdminOverview | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const abort = new AbortController();
    api
      .adminOverview(abort.signal)
      .then(setData)
      .catch(() => {
        if (!abort.signal.aborted) setProblem("Could not load the figures.");
      });
    return () => abort.abort();
  }, []);

  return (
    <main className="flex flex-col gap-6 px-5 py-8 sm:px-8">
      <AdminHeading
        title="Overview"
        blurb="How the marketplace is doing right now."
      />

      {problem && <Alert tone="error">{problem}</Alert>}

      {data === null ? (
        <Placeholder />
      ) : (
        <>
          <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Figure
              label="Members"
              value={data.members.total}
              foot={`${data.members.joined_this_week} joined this week`}
            />
            <Figure
              label="Live listings"
              value={data.listings.total}
              foot={`${data.listings.added_this_week} added this week`}
            />
            <Figure
              label="Open reports"
              value={data.reports.open}
              to="/admin/reports"
              tone={data.reports.open > 0 ? "warn" : undefined}
              foot={`${data.reports.total} all time`}
            />
            <Figure
              label="Settled sales"
              value={formatMoney(String(data.orders.settled_value))}
              foot={`${data.orders.paid} paid orders`}
            />
          </section>

          <Activity days={data.activity} />

          <div className="grid gap-4 lg:grid-cols-3">
            <Panel title="Listings" to="/admin/listings">
              <Row label="Available" value={data.listings.available} />
              <Row label="Reserved" value={data.listings.reserved} />
              <Row label="Sold" value={data.listings.sold} />
              <Row
                label="Flagged"
                value={data.listings.flagged}
                tone={data.listings.flagged > 0 ? "flag" : undefined}
              />
              <Row label="Taken down" value={data.listings.removed} />
              <Row
                label="Deleted by seller"
                value={data.listings.deleted_by_seller}
              />
            </Panel>

            <Panel title="Members" to="/admin/users">
              <Row label="With a listing" value={data.members.selling} />
              <Row
                label="Joined this week"
                value={data.members.joined_this_week}
              />
              <Row
                label="Suspended"
                value={data.members.suspended}
                tone={data.members.suspended > 0 ? "flag" : undefined}
              />
              <Row label="Administrators" value={data.members.staff} />
            </Panel>

            <Panel title="Orders">
              <Row label="Awaiting payment" value={data.orders.pending} />
              <Row label="Paid" value={data.orders.paid} />
              <Row label="Cancelled" value={data.orders.cancelled} />
              <Row label="Expired" value={data.orders.expired} />
            </Panel>
          </div>
        </>
      )}
    </main>
  );
}

function Placeholder() {
  return (
    <div className="flex flex-col gap-3" aria-hidden>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <div
            key={index}
            className="h-24 animate-pulse rounded-2xl border border-line bg-surface"
          />
        ))}
      </div>
      <div className="h-52 animate-pulse rounded-2xl border border-line bg-surface" />
    </div>
  );
}

function Figure({
  label,
  value,
  foot,
  to,
  tone,
}: {
  label: string;
  value: number | string;
  foot: string;
  to?: string;
  tone?: "warn";
}) {
  const body = (
    <>
      <p className="text-xs font-semibold tracking-wide text-ink-faint uppercase">
        {label}
      </p>
      <p
        className={`mt-1.5 text-3xl font-semibold tabular-nums ${
          tone === "warn" ? "text-warn-dark" : "text-ink"
        }`}
      >
        {value}
      </p>
      <p className="mt-1 text-xs text-ink-faint">{foot}</p>
    </>
  );

  const shell = "rounded-2xl border border-line bg-surface p-4";
  if (to === undefined) return <div className={shell}>{body}</div>;
  return (
    <Link
      to={to}
      className={`${shell} transition-colors duration-200 hover:border-line-strong`}
    >
      {body}
    </Link>
  );
}

function Panel({
  title,
  to,
  children,
}: {
  title: string;
  to?: string;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-2xl border border-line bg-surface p-4">
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-xs font-semibold tracking-wide text-ink-faint uppercase">
          {title}
        </h2>
        {to !== undefined && (
          <Link
            to={to}
            className="text-xs font-medium text-brand-dark underline underline-offset-4 transition-opacity duration-200 hover:opacity-70"
          >
            Manage
          </Link>
        )}
      </div>
      <dl className="mt-3 flex flex-col gap-2">{children}</dl>
    </section>
  );
}

function Row({
  label,
  value,
  tone,
}: {
  label: string;
  value: number;
  tone?: "flag";
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 text-sm">
      <dt className="text-ink-soft">{label}</dt>
      <dd
        className={`font-medium tabular-nums ${
          tone === "flag" ? "text-flag" : "text-ink"
        }`}
      >
        {value}
      </dd>
    </div>
  );
}

const SERIES = [
  { key: "joined", label: "Sign-ups", bar: "bg-brand" },
  { key: "listed", label: "Listings", bar: "bg-warn" },
  { key: "ordered", label: "Orders", bar: "bg-ink-faint" },
] as const;

function barHeight(value: number, peak: number) {
  if (value === 0) return "0%";
  return `${Math.max(3, (value / peak) * 100)}%`;
}

function Activity({ days }: { days: AdminOverview["activity"] }) {
  const [active, setActive] = useState<number | null>(null);
  const peak = Math.max(
    1,
    ...days.flatMap((day) => [day.joined, day.listed, day.ordered]),
  );

  return (
    <section className="rounded-2xl border border-line bg-surface p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <h2 className="text-xs font-semibold tracking-wide text-ink-faint uppercase">
          Last 14 days
        </h2>
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-soft">
          {SERIES.map((series) => (
            <li key={series.key} className="flex items-center gap-1.5">
              <span
                aria-hidden
                className={`size-2 rounded-full ${series.bar}`}
              />
              {series.label}
            </li>
          ))}
        </ul>
      </div>

      <ol
        className="mt-4 flex items-end gap-1.5"
        onMouseLeave={() => setActive(null)}
      >
        {days.map((day, index) => {
          const lit = active === null || active === index;
          return (
            <li
              key={day.date}
              tabIndex={0}
              onMouseEnter={() => setActive(index)}
              onFocus={() => setActive(index)}
              onBlur={() => setActive(null)}
              className="relative flex min-w-0 flex-1 cursor-default flex-col gap-1.5 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-brand"
            >
              {active === index && (
                <Readout day={day} index={index} total={days.length} />
              )}
              <div className="flex h-36 items-end justify-center gap-0.5">
                {SERIES.map((series) => (
                  <span
                    key={series.key}
                    aria-hidden
                    className={`w-full max-w-2 origin-bottom animate-grow rounded-t-sm ${series.bar} transition-[height,opacity,transform] duration-300 ease-soft ${
                      active === index
                        ? "scale-x-125 opacity-100"
                        : lit
                          ? "opacity-100"
                          : "opacity-25"
                    }`}
                    style={{
                      height: barHeight(day[series.key], peak),
                      animationDelay: `${index * 30}ms`,
                    }}
                  />
                ))}
              </div>
              <span
                className={`truncate text-center text-[11px] tabular-nums transition-colors duration-200 ${
                  active === index ? "font-medium text-ink" : "text-ink-faint"
                }`}
              >
                {day.date.slice(8)}
              </span>
              <span className="sr-only">
                {formatDate(day.date)}: {day.joined} sign-ups, {day.listed}{" "}
                listings, {day.ordered} orders
              </span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function Readout({
  day,
  index,
  total,
}: {
  day: AdminOverview["activity"][number];
  index: number;
  total: number;
}) {
  const side = index < total / 2 ? "left-full ml-2" : "right-full mr-2";

  return (
    <div
      aria-hidden
      className={`pointer-events-none absolute top-0 z-10 w-max animate-pop rounded-xl bg-ink px-2.5 py-1.5 shadow-float [animation-duration:0.15s] ${side}`}
    >
      <p className="text-xs font-medium text-paper">{formatDate(day.date)}</p>
      <dl className="mt-1.5 flex flex-col gap-1">
        {SERIES.map((series) => (
          <div key={series.key} className="flex items-center gap-2 text-xs">
            <span className={`size-2 shrink-0 rounded-full ${series.bar}`} />
            <dt className="text-paper/65">{series.label}</dt>
            <dd className="ml-auto font-semibold tabular-nums text-paper">
              {day[series.key]}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}
