import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { ApiError, api } from "../../lib/api";
import type { AdminListing } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import { formatMoney } from "../../lib/product";
import { AdminHeading } from "./AdminHeading";

export function AdminListings() {
  useDocumentTitle("Products · Admin");
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <main className="flex flex-col gap-5 px-5 py-8 sm:px-8">
      <AdminHeading
        title="Products"
        blurb="Every listing on the market, including the ones taken down."
      />
      {problem && <Alert tone="error">{problem}</Alert>}
      <ListingList onProblem={setProblem} />
    </main>
  );
}

function ListingList({
  onProblem,
}: {
  onProblem: (message: string | null) => void;
}) {
  const [params, setParams] = useSearchParams();
  const seller = params.get("seller") ?? "";
  const [term, setTerm] = useState("");
  const [flagged, setFlagged] = useState(false);
  const [removed, setRemoved] = useState(false);
  const [rows, setRows] = useState<AdminListing[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams();
    if (seller) query.set("seller", seller);
    if (term) query.set("q", term);
    if (flagged) query.set("flagged", "1");
    if (removed) query.set("removed", "1");
    const timer = window.setTimeout(() => {
      api
        .adminListings(query.toString() ? `?${query}` : "", controller.signal)
        .then(setRows)
        .catch((error) => {
          if (controller.signal.aborted) return;
          setRows([]);
          onProblem(
            error instanceof ApiError
              ? error.message
              : "Could not load listings.",
          );
        });
    }, 250);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [seller, term, flagged, removed, attempt, onProblem]);

  async function decide(listing: AdminListing) {
    setBusyId(listing.id);
    onProblem(null);
    try {
      if (listing.is_deleted) await api.restoreListing(listing.id);
      else await api.takeDownListing(listing.id);
      setAttempt((n) => n + 1);
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not change that listing.",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      {seller && (
        <p className="flex flex-wrap items-center gap-2 text-sm text-ink-soft">
          Showing everything listed by
          <Link
            to={`/users/${encodeURIComponent(seller)}`}
            className="font-medium text-ink underline underline-offset-4"
          >
            @{seller}
          </Link>
          <button
            type="button"
            onClick={() => setParams({}, { replace: true })}
            className="cursor-pointer rounded-lg border border-line bg-surface px-2 py-0.5 text-xs font-medium text-ink-soft transition-colors duration-200 hover:text-ink"
          >
            Show everyone
          </button>
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <input
          value={term}
          onChange={(event) => setTerm(event.target.value)}
          placeholder="Search listings"
          aria-label="Search listings"
          className="min-w-0 flex-1 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm text-ink focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none"
        />
        <button
          type="button"
          aria-pressed={flagged}
          onClick={() => setFlagged((on) => !on)}
          className={`cursor-pointer rounded-xl border px-3 py-2.5 text-sm font-medium transition-colors duration-200 ${
            flagged
              ? "border-ink bg-ink text-paper"
              : "border-line bg-surface text-ink-soft hover:text-ink"
          }`}
        >
          Reported only
        </button>
        <button
          type="button"
          aria-pressed={removed}
          onClick={() => setRemoved((on) => !on)}
          className={`cursor-pointer rounded-xl border px-3 py-2.5 text-sm font-medium transition-colors duration-200 ${
            removed
              ? "border-ink bg-ink text-paper"
              : "border-line bg-surface text-ink-soft hover:text-ink"
          }`}
        >
          Taken down only
        </button>
      </div>

      {rows === null ? (
        <Skeleton />
      ) : rows.length === 0 ? (
        <Empty>No listing matches that.</Empty>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((listing) => (
            <li
              key={listing.id}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-surface p-3"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/products/${listing.id}`}
                    className="truncate text-sm font-medium text-ink transition-colors duration-200 hover:text-brand-dark"
                  >
                    {listing.title}
                  </Link>
                  {listing.open_reports > 0 && (
                    <span className="rounded-md bg-flag-tint px-1.5 py-0.5 text-[10px] font-semibold text-flag uppercase">
                      {listing.open_reports} reported
                    </span>
                  )}
                  {listing.is_deleted && (
                    <span className="rounded-md bg-paper px-1.5 py-0.5 text-[10px] font-semibold text-ink-faint uppercase">
                      Taken down
                    </span>
                  )}
                </span>
                <span className="truncate text-xs text-ink-faint">
                  {formatMoney(listing.price, true)} · {listing.category} ·{" "}
                  <Link
                    to={`/admin/listings?seller=${encodeURIComponent(listing.seller.username)}`}
                    className="underline underline-offset-2 transition-colors duration-200 hover:text-ink"
                  >
                    @{listing.seller.username}
                  </Link>{" "}
                  · {listing.status}
                </span>
              </div>
              {listing.is_deleted ? (
                <Button
                  variant="ghost"
                  loading={busyId === listing.id}
                  onClick={() => decide(listing)}
                >
                  Restore
                </Button>
              ) : (
                <Button
                  variant="danger"
                  loading={busyId === listing.id}
                  onClick={() => decide(listing)}
                >
                  Take down
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function Skeleton() {
  return (
    <div className="flex flex-col gap-2">
      {[0, 1, 2].map((slot) => (
        <div
          key={slot}
          className="h-24 animate-pulse rounded-2xl border border-line bg-surface"
        />
      ))}
    </div>
  );
}

function Empty({ children }: { children: React.ReactNode }) {
  return (
    <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-14 text-center text-sm text-ink-soft">
      {children}
    </div>
  );
}
