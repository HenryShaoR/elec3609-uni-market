import { useEffect, useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useSearchParams,
} from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type {
  AdminListing,
  AdminMember,
  AdminReport,
  AdminSummary,
  User,
} from "../lib/api";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import { formatDate, formatMoney } from "../lib/product";
import { REPORT_BADGE, REPORT_STATUS_STYLES } from "../lib/report";

type Tab = "reports" | "members" | "listings";

const TABS: { key: Tab; label: string }[] = [
  { key: "reports", label: "Reports" },
  { key: "members", label: "Members" },
  { key: "listings", label: "Listings" },
];

export function AdminDashboard() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { user, loaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useDocumentTitle("Administration");

  const tab = (params.get("tab") as Tab) || "reports";
  const [summary, setSummary] = useState<AdminSummary | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [beat, setBeat] = useState(0);

  useEffect(() => {
    if (loaded && (user === null || !user.is_staff)) {
      navigate(user === null ? loginPath("/admin") : "/products", {
        replace: true,
      });
    }
  }, [loaded, user, navigate]);

  useEffect(() => {
    api
      .adminSummary()
      .then(setSummary)
      .catch(() => undefined);
  }, [beat]);

  function setTab(next: Tab) {
    const merged = new URLSearchParams(params);
    if (next === "reports") merged.delete("tab");
    else merged.set("tab", next);
    setParams(merged, { replace: true });
  }

  if (!loaded || user === null || !user.is_staff) return null;

  return (
    <main className="mx-auto flex max-w-5xl flex-col gap-5 px-5 py-8 sm:px-8">
      <BackLink />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-ink">
          Administration
        </h1>
        {summary && (
          <span className="text-sm tabular-nums text-ink-soft">
            {summary.open} open · {summary.members} members · {summary.listings}{" "}
            listings
          </span>
        )}
      </div>

      {problem && <Alert tone="error">{problem}</Alert>}

      <div
        role="tablist"
        aria-label="Administration section"
        className="flex w-full gap-1 rounded-xl border border-line bg-surface p-1"
      >
        {TABS.map((entry) => (
          <button
            key={entry.key}
            role="tab"
            type="button"
            aria-selected={tab === entry.key}
            onClick={() => setTab(entry.key)}
            className={`flex-1 cursor-pointer rounded-lg px-3 py-2 text-sm font-medium transition-[background-color,color] duration-200 ease-soft ${
              tab === entry.key
                ? "bg-brand-tint text-brand-dark"
                : "text-ink-soft hover:text-ink"
            }`}
          >
            {entry.label}
          </button>
        ))}
      </div>

      {tab === "reports" && (
        <ReportQueue
          onProblem={setProblem}
          onChanged={() => setBeat((n) => n + 1)}
        />
      )}
      {tab === "members" && (
        <MemberList
          onProblem={setProblem}
          onChanged={() => setBeat((n) => n + 1)}
        />
      )}
      {tab === "listings" && (
        <ListingList
          onProblem={setProblem}
          onChanged={() => setBeat((n) => n + 1)}
        />
      )}
    </main>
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

function ReportQueue({
  onProblem,
  onChanged,
}: {
  onProblem: (message: string | null) => void;
  onChanged: () => void;
}) {
  const [state, setState] = useState("open");
  const [rows, setRows] = useState<AdminReport[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [openId, setOpenId] = useState<number | null>(null);
  const [note, setNote] = useState("");
  const [takeDown, setTakeDown] = useState(false);
  const [suspend, setSuspend] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    api
      .adminReports(state, controller.signal)
      .then(setRows)
      .catch((error) => {
        if (controller.signal.aborted) return;
        setRows([]);
        onProblem(
          error instanceof ApiError ? error.message : "Could not load reports.",
        );
      });
    return () => controller.abort();
  }, [state, attempt, onProblem]);

  async function decide(report: AdminReport, verdict: string) {
    setBusy(true);
    onProblem(null);
    try {
      await api.resolveReport(report.id, {
        status: verdict,
        note: note.trim(),
        take_down: verdict === "upheld" ? takeDown : false,
        suspend_seller: verdict === "upheld" ? suspend : false,
      });
      setOpenId(null);
      setNote("");
      setTakeDown(false);
      setSuspend(false);
      setAttempt((n) => n + 1);
      onChanged();
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not resolve that report.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="flex flex-wrap gap-1.5">
        {[
          { value: "open", label: "Open" },
          { value: "upheld", label: "Upheld" },
          { value: "dismissed", label: "Dismissed" },
          { value: "", label: "All" },
        ].map((filter) => (
          <button
            key={filter.value || "all"}
            type="button"
            aria-pressed={state === filter.value}
            onClick={() => setState(filter.value)}
            className={`cursor-pointer rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors duration-200 ${
              state === filter.value
                ? "border-ink bg-ink text-paper"
                : "border-line bg-surface text-ink-soft hover:text-ink"
            }`}
          >
            {filter.label}
          </button>
        ))}
      </div>

      {rows === null ? (
        <Skeleton />
      ) : rows.length === 0 ? (
        <Empty>Nothing in this queue.</Empty>
      ) : (
        <ul className="stagger flex flex-col gap-3">
          {rows.map((report) => (
            <li
              key={report.id}
              className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 flex-col gap-1">
                  {report.product ? (
                    <Link
                      to={`/products/${report.product.id}`}
                      className="truncate text-sm font-medium text-ink transition-colors duration-200 hover:text-brand-dark"
                    >
                      {report.product.title}
                    </Link>
                  ) : (
                    <span className="text-sm font-medium text-ink-faint">
                      Listing removed
                    </span>
                  )}
                  <span className="text-xs text-ink-soft">
                    {report.reason_label} · reported by{" "}
                    <Link
                      to={`/users/${report.reporter.username}`}
                      className="underline underline-offset-2"
                    >
                      @{report.reporter.username}
                    </Link>
                    {report.seller && (
                      <>
                        {" "}
                        · seller{" "}
                        <Link
                          to={`/users/${report.seller.username}`}
                          className="underline underline-offset-2"
                        >
                          @{report.seller.username}
                        </Link>
                      </>
                    )}{" "}
                    · {formatDate(report.created_at)}
                  </span>
                </div>
                <span
                  className={`${REPORT_BADGE} ${REPORT_STATUS_STYLES[report.status] ?? ""}`}
                >
                  {report.status_label}
                </span>
              </div>

              {report.detail && (
                <p className="rounded-xl border border-line bg-paper px-3 py-2 text-sm leading-relaxed text-ink-soft">
                  {report.detail}
                </p>
              )}

              {report.resolution_note && (
                <p className="text-xs leading-relaxed text-ink-faint">
                  <span className="font-medium text-ink">Outcome: </span>
                  {report.resolution_note}
                </p>
              )}

              {["open", "reviewing"].includes(report.status) &&
                (openId === report.id ? (
                  <div className="flex flex-col gap-3 rounded-xl border border-line bg-paper p-3">
                    <textarea
                      rows={2}
                      maxLength={500}
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="What did you decide, and why?"
                      aria-label="Resolution note"
                      className="resize-none rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none"
                    />
                    <div className="flex flex-wrap items-center gap-4 text-xs text-ink-soft">
                      <label className="flex cursor-pointer items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={takeDown}
                          onChange={(event) =>
                            setTakeDown(event.target.checked)
                          }
                        />
                        Take the listing down
                      </label>
                      <label className="flex cursor-pointer items-center gap-1.5">
                        <input
                          type="checkbox"
                          checked={suspend}
                          onChange={(event) => setSuspend(event.target.checked)}
                        />
                        Suspend the seller
                      </label>
                      <span className="text-ink-faint">
                        (only applied when upheld)
                      </span>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        variant="ghost"
                        disabled={busy}
                        onClick={() => setOpenId(null)}
                      >
                        Cancel
                      </Button>
                      <Button
                        variant="ghost"
                        loading={busy}
                        onClick={() => decide(report, "dismissed")}
                      >
                        Dismiss
                      </Button>
                      <Button
                        variant="danger"
                        loading={busy}
                        onClick={() => decide(report, "upheld")}
                      >
                        Uphold
                      </Button>
                    </div>
                  </div>
                ) : (
                  <Button
                    variant="ghost"
                    onClick={() => {
                      setOpenId(report.id);
                      setNote("");
                      setTakeDown(false);
                      setSuspend(false);
                    }}
                  >
                    Review
                  </Button>
                ))}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function MemberList({
  onProblem,
  onChanged,
}: {
  onProblem: (message: string | null) => void;
  onChanged: () => void;
}) {
  const [term, setTerm] = useState("");
  const [rows, setRows] = useState<AdminMember[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      api
        .adminMembers(
          term ? `?q=${encodeURIComponent(term)}` : "",
          controller.signal,
        )
        .then(setRows)
        .catch((error) => {
          if (controller.signal.aborted) return;
          setRows([]);
          onProblem(
            error instanceof ApiError
              ? error.message
              : "Could not load members.",
          );
        });
    }, 250);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [term, attempt, onProblem]);

  async function toggle(member: AdminMember) {
    setBusyId(member.id);
    onProblem(null);
    try {
      if (member.is_active) await api.suspendMember(member.id);
      else await api.restoreMember(member.id);
      setAttempt((n) => n + 1);
      onChanged();
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not change that member.",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <input
        value={term}
        onChange={(event) => setTerm(event.target.value)}
        placeholder="Search by username or email"
        aria-label="Search members"
        className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm text-ink focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none"
      />

      {rows === null ? (
        <Skeleton />
      ) : rows.length === 0 ? (
        <Empty>No member matches that.</Empty>
      ) : (
        <ul className="flex flex-col gap-2">
          {rows.map((member) => (
            <li
              key={member.id}
              className="flex flex-wrap items-center gap-3 rounded-2xl border border-line bg-surface p-3"
            >
              <div className="flex min-w-0 flex-1 flex-col gap-0.5">
                <span className="flex flex-wrap items-center gap-2">
                  <Link
                    to={`/users/${member.username}`}
                    className="truncate text-sm font-medium text-ink transition-colors duration-200 hover:text-brand-dark"
                  >
                    {member.display_name || member.username}
                  </Link>
                  {member.is_staff && (
                    <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[10px] font-semibold text-brand-dark uppercase">
                      Admin
                    </span>
                  )}
                  {!member.is_active && (
                    <span className="rounded-md bg-flag-tint px-1.5 py-0.5 text-[10px] font-semibold text-flag uppercase">
                      Suspended
                    </span>
                  )}
                </span>
                <span className="truncate text-xs text-ink-faint">
                  @{member.username} · {member.listing_count} listings ·{" "}
                  {member.report_count} reports · joined{" "}
                  {formatDate(member.date_joined)}
                </span>
              </div>
              {!member.is_staff && (
                <Button
                  variant={member.is_active ? "danger" : "ghost"}
                  loading={busyId === member.id}
                  onClick={() => toggle(member)}
                >
                  {member.is_active ? "Suspend" : "Restore"}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function ListingList({
  onProblem,
  onChanged,
}: {
  onProblem: (message: string | null) => void;
  onChanged: () => void;
}) {
  const [term, setTerm] = useState("");
  const [flagged, setFlagged] = useState(false);
  const [rows, setRows] = useState<AdminListing[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    const query = new URLSearchParams();
    if (term) query.set("q", term);
    if (flagged) query.set("flagged", "1");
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
  }, [term, flagged, attempt, onProblem]);

  async function takeDown(listing: AdminListing) {
    setBusyId(listing.id);
    onProblem(null);
    try {
      await api.takeDownListing(listing.id);
      setAttempt((n) => n + 1);
      onChanged();
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not take that listing down.",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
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
                </span>
                <span className="truncate text-xs text-ink-faint">
                  {formatMoney(listing.price, true)} · {listing.category} · @
                  {listing.seller.username} · {listing.status}
                </span>
              </div>
              {listing.status !== "sold" && (
                <Button
                  variant="danger"
                  loading={busyId === listing.id}
                  onClick={() => takeDown(listing)}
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
