import { useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { CategoryFilter } from "../../components/CategoryFilter";
import { Select } from "../../components/Select";
import { ApiError, api } from "../../lib/api";
import type { AdminListing, Category } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import { useDebounce } from "../../lib/useDebounce";
import { STATUS_LABELS, formatMoney, removalLabel } from "../../lib/product";
import { ListEmpty, ListSkeleton } from "../../components/ListPlaceholder";
import { AdminHeading } from "./AdminHeading";
import { AdminProductModal } from "../../components/AdminProductModal";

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

const STATUS_FILTERS = [
  { value: "", label: "Any status" },
  { value: "available", label: "On sale" },
  { value: "reserved", label: "Reserved" },
  { value: "sold", label: "Sold" },
  { value: "removed", label: "Taken down" },
  { value: "deleted", label: "Deleted by seller" },
  { value: "high_risk", label: "High risk" },
];

const SORTS = [
  { value: "", label: "Newest first" },
  { value: "oldest", label: "Oldest first" },
  { value: "reported", label: "Most reported" },
  { value: "price_high", label: "Price, high to low" },
  { value: "price_low", label: "Price, low to high" },
];

function ListingList({
  onProblem,
}: {
  onProblem: (message: string | null) => void;
}) {
  const [params, setParams] = useSearchParams();
  const seller = params.get("seller") ?? "";
  const category = params.get("category") ?? "";
  const status = params.get("status") ?? "";
  const sort = params.get("sort") ?? "";
  const [categories, setCategories] = useState<Category[]>([]);
  const chips = useRef<HTMLFormElement>(null);
  const [term, setTerm] = useState("");
  const debouncedTerm = useDebounce(term, 250);
  const [flagged, setFlagged] = useState(false);
  const [rows, setRows] = useState<AdminListing[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [inspectListing, setInspectListing] = useState<AdminListing | null>(
    null,
  );

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams();
    if (seller) query.set("seller", seller);
    if (debouncedTerm) query.set("q", debouncedTerm);
    if (category) query.set("category", category);
    if (status) query.set("status", status);
    if (sort) query.set("sort", sort);
    if (flagged) query.set("flagged", "1");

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

    return () => {
      controller.abort();
    };
  }, [
    seller,
    debouncedTerm,
    category,
    status,
    sort,
    flagged,
    attempt,
    onProblem,
  ]);

  useEffect(() => {
    api
      .categories()
      .then(setCategories)
      .catch(() => setCategories([]));
  }, []);

  function narrow(key: string, value: string) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  }

  function pickCategories() {
    if (!chips.current) return;
    narrow(
      "category",
      String(new FormData(chips.current).get("category") ?? ""),
    );
  }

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
          Showing everything listed by{" "}
          <span className="font-semibold text-ink">@{seller}</span>
          <button
            type="button"
            onClick={() => narrow("seller", "")}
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
        <Select
          value={status}
          onChange={(value) => narrow("status", value)}
          options={STATUS_FILTERS}
          ariaLabel="Listing status"
          className="w-40"
        />
        <Select
          value={sort}
          onChange={(value) => narrow("sort", value)}
          options={SORTS}
          ariaLabel="Sort listings"
          className="w-44"
        />
      </div>

      {categories.length > 0 && (
        <form ref={chips} onSubmit={(event) => event.preventDefault()}>
          <CategoryFilter
            categories={categories}
            name="category"
            defaultValue={category}
            onSelect={pickCategories}
          />
        </form>
      )}

      {rows === null ? (
        <ListSkeleton />
      ) : rows.length === 0 ? (
        <ListEmpty>No listing matches that.</ListEmpty>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((listing) => (
            <li
              key={listing.id}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-surface p-3"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setInspectListing(listing)}
                    className="truncate text-left text-sm font-medium text-ink transition-colors duration-200 hover:text-brand-dark cursor-pointer"
                    title="Click to view listing audit details"
                  >
                    {listing.title}
                  </button>
                  {listing.open_reports > 0 && (
                    <span className="rounded-md bg-flag-tint px-1.5 py-0.5 text-[10px] font-semibold text-flag uppercase">
                      {listing.open_reports} reported
                    </span>
                  )}
                  {listing.is_deleted && (
                    <span className="rounded-md bg-paper px-1.5 py-0.5 text-[10px] font-semibold text-ink-faint uppercase">
                      {removalLabel(listing.removed_by)}
                    </span>
                  )}
                  {listing.high_risk_at && (
                    <span className="rounded-md bg-flag-tint px-1.5 py-0.5 text-[10px] font-semibold text-flag uppercase">
                      High risk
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
                  </Link>
                  {!listing.is_deleted &&
                    ` · ${STATUS_LABELS[listing.status] ?? listing.status}`}
                </span>
              </div>
              {listing.removed_by === "seller" ||
              listing.high_risk_at ? null : listing.is_deleted ? (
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
                  {listing.status === "sold" ? "Mark high risk" : "Take down"}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      {inspectListing && (
        <AdminProductModal
          product={inspectListing}
          onClose={() => setInspectListing(null)}
        />
      )}
    </>
  );
}
