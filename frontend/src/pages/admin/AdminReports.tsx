import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { Modal } from "../../components/Modal";
import { ApiError, api } from "../../lib/api";
import type { AdminReport, ReportedProduct } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import {
  CONDITION_LABELS,
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  removalLabel,
  formatDate,
  formatMoney,
} from "../../lib/product";
import { ListEmpty, ListSkeleton } from "../../components/ListPlaceholder";
import { AdminHeading } from "./AdminHeading";

export function AdminReports() {
  useDocumentTitle("Reports · Admin");
  const [problem, setProblem] = useState<string | null>(null);
  const [outcome, setOutcome] = useState<string | null>(null);

  return (
    <main className="flex flex-col gap-5 px-5 py-8 sm:px-8">
      <AdminHeading
        title="Tickets & Reports"
        blurb="Review flagged listing tickets: approve to keep the listing and close the ticket, or reject to take down the listing and close the ticket."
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
  const [state, setState] = useState<"unresolved" | "resolved">("unresolved");
  const [rows, setRows] = useState<AdminReport[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busy, setBusy] = useState(false);
  const [confirmAction, setConfirmAction] = useState<{
    report: AdminReport;
    decision: "approve" | "reject";
  } | null>(null);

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

  async function executeDecision() {
    if (!confirmAction) return;
    const { report, decision } = confirmAction;
    setBusy(true);
    onProblem(null);
    onOutcome(null);
    try {
      const copy = decisionCopy(report.product);
      const updated = await api.resolveReport(report.id, {
        status: decision === "approve" ? "dismissed" : "upheld",
        note: decision === "approve" ? copy.approveNote : copy.rejectNote,
        take_down:
          decision === "reject" && caseOf(report.product) !== "settled",
      });
      onOutcome(outcomeMessage(decision, updated.product));
      setConfirmAction(null);
      setAttempt((n) => n + 1);
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not resolve this ticket. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {[
          { value: "unresolved", label: "Unresolved" },
          { value: "resolved", label: "Resolved" },
        ].map((filter) => (
          <button
            key={filter.value}
            type="button"
            aria-pressed={state === filter.value}
            onClick={() => setState(filter.value as "unresolved" | "resolved")}
            className={`cursor-pointer rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors duration-200 ${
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
        <ListSkeleton />
      ) : rows.length === 0 ? (
        <ListEmpty>
          {state === "unresolved"
            ? "Great! There are no unresolved tickets right now."
            : "No resolved tickets yet."}
        </ListEmpty>
      ) : (
        <ul className="stagger flex flex-col gap-3">
          {rows.map((report) => {
            const isUnresolved = ["open", "reviewing"].includes(report.status);

            return (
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
                    {report.reporter_order && (
                      <span className="w-fit rounded-md bg-warn-tint px-1.5 py-0.5 text-[11px] font-medium text-warn">
                        Order {report.reporter_order} ·{" "}
                        {report.order_status === "under_review"
                          ? "Completion paused"
                          : report.order_status}
                        {report.order_completion_due_at &&
                          ` · Completion due ${new Date(report.order_completion_due_at).toLocaleString()}`}
                      </span>
                    )}
                  </div>

                  {isUnresolved ? (
                    <span className="inline-block rounded-md border border-warn bg-warn-tint px-2.5 py-0.5 text-center text-xs font-semibold text-warn">
                      Unresolved
                    </span>
                  ) : report.status === "upheld" ? (
                    <span className="inline-block rounded-md border border-red-500/30 bg-red-500/10 px-2.5 py-0.5 text-center text-xs font-semibold text-red-600 dark:text-red-400">
                      {upheldLabel(report.product)}
                    </span>
                  ) : (
                    <span className="inline-block rounded-md border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-0.5 text-center text-xs font-semibold text-emerald-600 dark:text-emerald-400">
                      {report.product && !report.product.is_deleted
                        ? "Approved · Listing kept"
                        : "Approved"}
                    </span>
                  )}
                </div>

                {report.product && <ReportedListing product={report.product} />}

                <p className="rounded-xl border border-line bg-paper px-3 py-2 text-sm leading-relaxed text-ink-soft">
                  {report.detail || (
                    <span className="text-ink-faint italic">
                      The reporter did not describe the problem.
                    </span>
                  )}
                </p>

                {!isUnresolved && report.resolution_note && (
                  <div className="rounded-xl border border-line bg-paper px-3 py-2 text-xs leading-relaxed text-ink-soft">
                    <span className="font-semibold text-ink">Outcome: </span>
                    {report.resolution_note}
                    {report.resolved_at && (
                      <span className="ml-2 text-ink-faint">
                        ({formatDate(report.resolved_at)})
                      </span>
                    )}
                  </div>
                )}

                {isUnresolved && (
                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                    <span className="text-xs text-ink-faint">
                      Resolve ticket:
                    </span>
                    <div className="flex items-center gap-2">
                      <Button
                        variant="ghost"
                        className="border border-emerald-600/30 text-emerald-700 hover:bg-emerald-50 hover:text-emerald-800 dark:text-emerald-400 dark:hover:bg-emerald-950/40"
                        disabled={busy}
                        onClick={() =>
                          setConfirmAction({
                            report,
                            decision: "approve",
                          })
                        }
                      >
                        {decisionCopy(report.product).approve}
                      </Button>
                      <Button
                        variant="danger"
                        disabled={busy}
                        onClick={() =>
                          setConfirmAction({
                            report,
                            decision: "reject",
                          })
                        }
                      >
                        {decisionCopy(report.product).reject}
                      </Button>
                    </div>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}

      {confirmAction && (
        <Modal
          title={
            confirmAction.decision === "approve"
              ? decisionCopy(confirmAction.report.product).approveTitle
              : decisionCopy(confirmAction.report.product).rejectTitle
          }
          content={
            confirmAction.decision === "approve"
              ? decisionCopy(confirmAction.report.product).approveBody
              : decisionCopy(confirmAction.report.product).rejectBody
          }
          footer={
            <>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => setConfirmAction(null)}
              >
                Cancel
              </Button>
              {confirmAction.decision === "approve" ? (
                <Button
                  className="bg-emerald-600 hover:bg-emerald-700 text-white"
                  loading={busy}
                  onClick={executeDecision}
                >
                  {decisionCopy(confirmAction.report.product).confirmApprove}
                </Button>
              ) : (
                <Button
                  variant="danger"
                  loading={busy}
                  onClick={executeDecision}
                >
                  {decisionCopy(confirmAction.report.product).confirmReject}
                </Button>
              )}
            </>
          }
        />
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
              {removalLabel(product.removed_by)}
            </span>
          ) : (
            <span
              className={`${STATUS_BADGE} ${STATUS_STYLES[product.status] ?? ""}`}
            >
              {STATUS_LABELS[product.status] ?? product.status}
            </span>
          )}
          {product.high_risk_at && (
            <span
              className={`${STATUS_BADGE} border-flag bg-flag-tint text-flag`}
            >
              High risk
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

type TicketCase = "live" | "sold" | "settled";

function caseOf(product: ReportedProduct | null): TicketCase {
  if (!product || product.is_deleted || product.high_risk_at) return "settled";
  if (product.status === "sold") return "sold";
  return "live";
}

function settledReason(product: ReportedProduct | null) {
  if (!product) return "is no longer available";
  if (product.removed_by === "seller")
    return "was already deleted by the seller";
  if (product.is_deleted) return "is already off the market";
  return "is already marked high risk";
}

function decisionCopy(product: ReportedProduct | null) {
  const title = product?.title ?? "this listing";
  const kept = {
    approve: "Approve (Keep listing)",
    approveTitle: "Approve Ticket (Keep listing)",
    approveBody: `Are you sure you want to approve this ticket? The listing "${title}" will remain active on the marketplace and this ticket will be closed.`,
    confirmApprove: "Confirm Approve (Keep listing)",
    approveNote: "Approved: Listing kept on marketplace (ticket resolved)",
  };
  const situation = caseOf(product);
  if (situation === "live") {
    return {
      ...kept,
      reject: "Reject (Take down)",
      rejectTitle: "Reject Ticket (Take down listing)",
      rejectBody: `Are you sure you want to reject? This will immediately take down "${title}", cancel active buyer reservations, and batch reject all open tickets for this product.`,
      confirmReject: "Confirm Reject (Take down)",
      rejectNote:
        "Rejected: Listing taken down due to violation (ticket resolved)",
    };
  }
  if (situation === "sold") {
    return {
      ...kept,
      reject: "Reject (Mark high risk)",
      rejectTitle: "Reject Ticket (Mark high risk)",
      rejectBody: `"${title}" has already sold, so it will stay listed. Rejecting marks it high risk, warns its buyer so they can report the order, and closes all open tickets for this product.`,
      confirmReject: "Confirm Reject (Mark high risk)",
      rejectNote: "Rejected: Sold listing marked high risk (ticket resolved)",
    };
  }
  const reason = settledReason(product);
  return {
    approve: "Dismiss Ticket",
    approveTitle: "Dismiss Ticket",
    approveBody: `The listing "${title}" ${reason}. Are you sure you want to dismiss and close this ticket?`,
    confirmApprove: "Confirm Dismiss",
    approveNote: `Dismissed: Listing ${reason}.`,
    reject: "Uphold Violation",
    rejectTitle: "Uphold Violation",
    rejectBody: `The listing "${title}" ${reason}. Are you sure you want to uphold this violation and close the ticket?`,
    confirmReject: "Confirm Uphold",
    rejectNote: `Upheld: Violation confirmed (listing ${reason}).`,
  };
}

function outcomeMessage(
  decision: "approve" | "reject",
  product: ReportedProduct | null,
) {
  if (decision === "approve") {
    return product && !product.is_deleted
      ? "Ticket resolved: approved. This listing has been kept and this ticket is closed."
      : `Ticket dismissed. The listing ${settledReason(product)}.`;
  }
  if (product?.removed_by === "seller") {
    return "Ticket resolved: violation upheld. The seller had already deleted the listing.";
  }
  if (product?.is_deleted) {
    return "Tickets resolved: rejected. The listing has been taken down immediately and all related open tickets have been closed.";
  }
  if (product?.high_risk_at) {
    return "Tickets resolved: rejected. The listing had already sold, so it is now marked high risk, its buyer has been warned, and all related open tickets have been closed.";
  }
  return "Ticket resolved: violation upheld.";
}

function upheldLabel(product: ReportedProduct | null) {
  if (product?.removed_by === "seller") return "Upheld · Seller had deleted it";
  if (product?.is_deleted) return "Rejected · Listing taken down";
  if (product?.high_risk_at) return "Rejected · Marked high risk";
  return "Rejected";
}
