import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { ApiError, api } from "../../lib/api";
import type { AdminReport, ReportedProduct } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import {
  CONDITION_LABELS,
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  formatDate,
  formatMoney,
} from "../../lib/product";
import { REPORT_BADGE, REPORT_STATUS_STYLES } from "../../lib/report";
import { AdminHeading } from "./AdminHeading";

export function AdminReports() {
  useDocumentTitle("Reports · Admin");
  const [problem, setProblem] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);

  return (
    <main className="flex flex-col gap-5 px-5 py-8 sm:px-8">
      <AdminHeading
        title="Reports"
        blurb="Decide what happens to the things members have flagged."
      />
      {problem && <Alert tone="error">{problem}</Alert>}
      {outcome && <Alert tone="success">{outcome}</Alert>}
      <ReportQueue onProblem={setProblem} onOutcome={setOutcome} />
    </main>
  );
}

function ReportQueue({
  onProblem,
  onOutcome,
}: {
  onProblem: (message: string | null) => void;
  onOutcome: (message: string | null) => void;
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
    onOutcome(null);
    try {
      const updated = await api.resolveReport(report.id, {
        status: verdict,
        note: note.trim(),
        take_down: takeDown,
        suspend_seller: suspend,
      });
      const done = [
        updated.product?.is_deleted ? "the listing is off the market" : null,
        suspend && updated.seller
          ? `@${updated.seller.username} is suspended`
          : null,
      ].filter(Boolean);
      onOutcome(
        `Report ${updated.status_label.toLowerCase()}` +
          (done.length ? ` — ${done.join(", ")}.` : "."),
      );
      window.scrollTo({ top: 0, behavior: "smooth" });
      setOpenId(null);
      setNote("");
      setTakeDown(false);
      setSuspend(false);
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not resolve that report.",
      );
    } finally {
      setAttempt((n) => n + 1);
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
                    <span className="truncate text-sm font-medium text-ink">
                      {report.product.title}
                    </span>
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
                        </Link>{" "}
                        (
                        <Link
                          to={`/admin/listings?seller=${encodeURIComponent(report.seller.username)}`}
                          className="underline underline-offset-2"
                        >
                          their listings
                        </Link>
                        )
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

              {report.product && <ReportedListing product={report.product} />}

              <p className="rounded-xl border border-line bg-paper px-3 py-2 text-sm leading-relaxed text-ink-soft">
                {report.detail || (
                  <span className="text-ink-faint italic">
                    The reporter did not describe the problem.
                  </span>
                )}
              </p>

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
                      placeholder="Decision description."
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

function ReportedListing({ product }: { product: ReportedProduct }) {
  const body = (
    <>
      {product.cover ? (
        <img
          src={product.cover}
          alt=""
          className="size-16 shrink-0 rounded-lg border border-line object-cover"
        />
      ) : (
        <span className="grid size-16 shrink-0 place-items-center rounded-lg border border-dashed border-line-strong text-[10px] text-ink-faint">
          No photo
        </span>
      )}
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-sm font-medium tabular-nums text-ink">
            {formatMoney(product.price, true)}
          </span>
          <span className="text-xs text-ink-faint">
            {product.category.name} · {CONDITION_LABELS[product.condition]}
          </span>
          {product.is_deleted ? (
            <span className={`${STATUS_BADGE} bg-paper text-ink-faint`}>
              Taken down
            </span>
          ) : (
            <span
              className={`${STATUS_BADGE} ${STATUS_STYLES[product.status] ?? ""}`}
            >
              {STATUS_LABELS[product.status] ?? product.status}
            </span>
          )}
        </span>
        <span className="line-clamp-2 text-xs leading-relaxed text-ink-soft">
          {product.description || "No description."}
        </span>
      </span>
    </>
  );

  const shell =
    "flex items-start gap-3 rounded-xl border border-line bg-paper p-2.5";

  if (product.is_deleted) {
    return (
      <div className={shell} title="This listing is off the market">
        {body}
      </div>
    );
  }
  return (
    <Link
      to={`/products/${product.id}`}
      className={`${shell} transition-colors duration-200 hover:border-line-strong`}
    >
      {body}
    </Link>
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
