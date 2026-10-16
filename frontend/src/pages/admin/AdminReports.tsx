import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, MessageCircleMore, X } from "lucide-react";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { Modal } from "../../components/Modal";
import { ApiError, api } from "../../lib/api";
import type {
  AdminParty,
  AdminReport,
  AdminReportOrder,
  Message,
  ReportedProduct,
} from "../../lib/api";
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
import { ImageContainer } from "../../components/ImageContainer";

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

interface GroupedReport {
  key: string;
  product: ReportedProduct | null;
  reports: AdminReport[];
  isUnresolved: boolean;
  resolution_note?: string;
  resolved_at?: string | null;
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
    group: GroupedReport;
    decision: "approve" | "reject";
  } | null>(null);
  const [refundAction, setRefundAction] = useState<{
    group: GroupedReport;
    order: AdminReportOrder;
  } | null>(null);
  const [viewConversation, setViewConversation] = useState<{
    conversationId: number;
    reporter: AdminParty;
    seller: AdminParty | null;
    productTitle?: string;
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

  const groups = useMemo(() => {
    if (!rows) return null;
    const map = new Map<string, GroupedReport>();
    for (const report of rows) {
      const key = report.product
        ? `product-${report.product.id}`
        : `report-${report.id}`;
      let group = map.get(key);
      if (!group) {
        group = {
          key,
          product: report.product,
          reports: [],
          isUnresolved: false,
          resolution_note: report.resolution_note,
          resolved_at: report.resolved_at,
        };
        map.set(key, group);
      }
      group.reports.push(report);
      if (["open", "reviewing"].includes(report.status)) {
        group.isUnresolved = true;
      }
      if (!group.resolution_note && report.resolution_note) {
        group.resolution_note = report.resolution_note;
        group.resolved_at = report.resolved_at;
      }
    }
    return Array.from(map.values());
  }, [rows]);

  async function executeDecision() {
    if (!confirmAction) return;
    const { group, decision } = confirmAction;
    setBusy(true);
    onProblem(null);
    onOutcome(null);
    try {
      const hasOrder = Boolean(
        group.reports.some((r) => r.order || r.reporter_order),
      );
      const copy = decisionCopy(group.product, hasOrder);
      const openReports = group.reports.filter((r) =>
        ["open", "reviewing"].includes(r.status),
      );
      const targetReport = openReports[0] || group.reports[0];
      if (!targetReport) return;

      let updatedProduct = group.product;

      if (decision === "approve") {
        await Promise.all(
          openReports.map((r) =>
            api.resolveReport(r.id, {
              status: "dismissed",
              note: copy.approveNote,
              take_down: false,
            }),
          ),
        );
      } else {
        const updated = await api.resolveReport(targetReport.id, {
          status: "upheld",
          note: copy.rejectNote,
          take_down:
            decision === "reject" &&
            caseOf(group.product, hasOrder) !== "settled",
        });
        updatedProduct = updated.product;
      }

      onOutcome(outcomeMessage(decision, updatedProduct));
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

  async function executeRefund(nominatedAmount: number, note?: string) {
    if (!refundAction) return;
    const { group } = refundAction;
    setBusy(true);
    onProblem(null);
    onOutcome(null);
    try {
      const openReports = group.reports.filter((r) =>
        ["open", "reviewing"].includes(r.status),
      );
      const targetReport = openReports[0] || group.reports[0];
      if (!targetReport) return;

      const feeRefund = Math.round(nominatedAmount * 5) / 100;
      const buyerTotal = nominatedAmount + feeRefund;
      const defaultNote = `Refund of $${nominatedAmount.toFixed(2)} (+$${feeRefund.toFixed(2)} service fees) issued to buyer.`;

      await api.resolveReport(targetReport.id, {
        status: "upheld",
        refund_amount: nominatedAmount,
        note: note?.trim() || defaultNote,
        take_down: caseOf(group.product, true) !== "settled",
      });

      onOutcome(
        `Ticket resolved: refund of ${formatMoney(buyerTotal, true)} processed to buyer balance. Remainder paid to seller.`,
      );
      setRefundAction(null);
      setAttempt((n) => n + 1);
    } catch (error) {
      onProblem(
        error instanceof ApiError
          ? error.message
          : "Could not process refund. Please try again.",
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

      {groups === null ? (
        <ListSkeleton />
      ) : groups.length === 0 ? (
        <ListEmpty>
          {state === "unresolved"
            ? "Great! There are no unresolved tickets right now."
            : "No resolved tickets yet."}
        </ListEmpty>
      ) : (
        <ul className="stagger flex flex-col gap-3">
          {groups.map((group) => {
            const isUnresolved = group.isUnresolved;

            return (
              <li
                key={group.key}
                className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4"
              >
                {!isUnresolved && group.resolution_note && (
                  <div className="text-xs leading-relaxed text-ink-soft">
                    <span className="text-lg font-semibold text-ink">
                      Outcome:{" "}
                    </span>
                    <div>
                      {group.resolution_note}
                      {group.resolved_at && (
                        <span className="ml-2 text-ink-faint">
                          ({formatDate(group.resolved_at)})
                        </span>
                      )}
                    </div>
                  </div>
                )}

                {group.product && <ReportedListing product={group.product} />}

                {/* Summary of number of reports received */}
                <div className="flex w-full gap-2 items-center justify-between px-0.5 text-xs text-ink-soft">
                  <div className="border-b border-line w-full" />
                  <span className="shrink-0">
                    <span className="font-semibold text-ink">
                      {group.reports.length}
                    </span>{" "}
                    {group.reports.length === 1 ? "report" : "reports"} received
                  </span>
                  <div className="border-b border-line w-full" />
                </div>

                {/* List of reports for this product */}
                <div className="flex flex-col divide-y divide-line overflow-hidden rounded-xl border border-line bg-paper">
                  {group.reports.map((report) => (
                    <ReportItem
                      key={report.id}
                      report={report}
                      seller={group.product?.seller ?? null}
                      onViewConversation={(conversationId, reporter, seller) =>
                        setViewConversation({
                          conversationId,
                          reporter,
                          seller,
                          productTitle: group.product?.title,
                        })
                      }
                    />
                  ))}
                </div>

                {isUnresolved &&
                  (() => {
                    const hasOrder = Boolean(
                      group.reports.some((r) => r.order || r.reporter_order),
                    );
                    const copy = decisionCopy(group.product, hasOrder);
                    return (
                      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-3">
                        <Button
                          variant="ghost"
                          disabled={busy}
                          onClick={() =>
                            setConfirmAction({
                              group,
                              decision: "approve",
                            })
                          }
                        >
                          {copy.approve}
                        </Button>
                        <Button
                          variant="danger"
                          disabled={busy}
                          onClick={() => {
                            if (copy.reject === "Refund") {
                              const order = group.reports.find((r) => r.order)
                                ?.order || {
                                id: 0,
                                number:
                                  group.reports.find((r) => r.reporter_order)
                                    ?.reporter_order || "N/A",
                                price: group.product
                                  ? String(group.product.price)
                                  : "0.00",
                                delivery_fee: "0.00",
                                total: group.product
                                  ? String(group.product.price)
                                  : "0.00",
                                status: "paid" as const,
                                buyer: group.reports[0]?.reporter || null,
                              };
                              setRefundAction({ group, order });
                              return;
                            }
                            setConfirmAction({
                              group,
                              decision: "reject",
                            });
                          }}
                        >
                          {copy.reject}
                        </Button>
                      </div>
                    );
                  })()}
              </li>
            );
          })}
        </ul>
      )}

      {confirmAction &&
        (() => {
          const hasOrder = Boolean(
            confirmAction.group.reports.some(
              (r) => r.order || r.reporter_order,
            ),
          );
          const copy = decisionCopy(confirmAction.group.product, hasOrder);
          return (
            <Modal
              title={
                confirmAction.decision === "approve"
                  ? copy.approveTitle
                  : copy.rejectTitle
              }
              content={
                confirmAction.decision === "approve"
                  ? copy.approveBody
                  : copy.rejectBody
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
                      {copy.confirmApprove}
                    </Button>
                  ) : (
                    <Button
                      variant="danger"
                      loading={busy}
                      onClick={executeDecision}
                    >
                      {copy.confirmReject}
                    </Button>
                  )}
                </>
              }
            />
          );
        })()}

      {refundAction && (
        <RefundModal
          group={refundAction.group}
          order={refundAction.order}
          busy={busy}
          onClose={() => setRefundAction(null)}
          onConfirm={executeRefund}
        />
      )}

      {viewConversation && (
        <ConversationModal
          conversationId={viewConversation.conversationId}
          reporter={viewConversation.reporter}
          seller={viewConversation.seller}
          productTitle={viewConversation.productTitle}
          onClose={() => setViewConversation(null)}
        />
      )}
    </>
  );
}

function ReportItem({
  report,
  seller,
  onViewConversation,
}: {
  report: AdminReport;
  seller: AdminParty | null;
  onViewConversation?: (
    conversationId: number,
    reporter: AdminParty,
    seller: AdminParty | null,
  ) => void;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="flex flex-col">
      <button
        type="button"
        onClick={() => setExpanded((prev) => !prev)}
        className="flex w-full cursor-pointer items-center justify-between gap-3 px-3.5 py-2.5 text-left transition-colors duration-150 hover:bg-surface/60"
        aria-expanded={expanded}
      >
        <div className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-sm font-semibold text-ink">
            {report.reason_label || report.reason}
          </span>
          <span className="text-xs text-ink-soft">
            by{" "}
            <Link
              to={`/users/${report.reporter.username}`}
              onClick={(e) => e.stopPropagation()}
              className="font-medium text-ink hover:underline"
            >
              @{report.reporter.username}
            </Link>
          </span>
          {report.order ? (
            <Link
              to={`/orders/${report.order.number}`}
              onClick={(e) => e.stopPropagation()}
              className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[11px] text-ink-soft hover:border-line-strong hover:text-ink"
              title="View associated order"
            >
              Order #{report.order.number} (
              {formatMoney(report.order.total, true)})
            </Link>
          ) : report.reporter_order ? (
            <Link
              to={`/orders/${report.reporter_order}`}
              onClick={(e) => e.stopPropagation()}
              className="rounded border border-line bg-surface px-1.5 py-0.5 font-mono text-[11px] text-ink-soft hover:border-line-strong hover:text-ink"
              title="View associated order"
            >
              Order #{report.reporter_order}
            </Link>
          ) : null}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          <span className="text-xs tabular-nums text-ink-faint">
            {formatDate(report.created_at)}
          </span>
          <ChevronDown
            className={`size-4 text-ink-faint transition-transform duration-200 ${
              expanded ? "rotate-180" : ""
            }`}
          />
        </div>
      </button>

      {expanded && (
        <div className="border-t border-line/60 bg-surface/40 px-3.5 py-2.5 text-xs text-ink-soft">
          <p className="text-sm leading-relaxed text-ink">
            {report.detail || (
              <span className="italic text-ink-faint">
                The reporter did not describe the problem.
              </span>
            )}
          </p>
          {report.conversation_id && (
            <div className="mt-2.5 flex items-center">
              <button
                type="button"
                onClick={() =>
                  onViewConversation?.(
                    report.conversation_id!,
                    report.reporter,
                    seller,
                  )
                }
                className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:border-brand hover:text-brand hover:bg-brand-tint/30 cursor-pointer"
              >
                <MessageCircleMore className="size-3.5" />
                <span>View Conversation History</span>
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function ConversationModal({
  conversationId,
  reporter,
  seller,
  productTitle,
  onClose,
}: {
  conversationId: number;
  reporter: AdminParty;
  seller: AdminParty | null;
  productTitle?: string;
  onClose: () => void;
}) {
  const [messages, setMessages] = useState<Message[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loading = messages === null && !error;

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  useEffect(() => {
    let active = true;
    api
      .messages(conversationId)
      .then((data) => {
        if (active) setMessages(data);
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof ApiError ? err.message : "Could not load messages.",
          );
        }
      });

    return () => {
      active = false;
    };
  }, [conversationId]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4 backdrop-blur-sm animate-rise">
      <div className="flex w-full max-w-xl flex-col gap-4 rounded-2xl border border-line bg-surface p-6 shadow-xl max-h-[85vh]">
        <div className="flex items-start justify-between gap-3 border-b border-line pb-3">
          <div className="flex flex-col gap-1 min-w-0">
            <div className="flex items-center gap-2">
              <MessageCircleMore className="size-5 text-brand shrink-0" />
              <h3 className="text-base font-semibold text-ink">
                Conversation History
              </h3>
            </div>
            <p className="text-xs text-ink-soft truncate">
              Between{" "}
              <span className="font-semibold text-ink">
                @{reporter.username}
              </span>{" "}
              (Reporter) and{" "}
              <span className="font-semibold text-ink">
                @{seller?.username ?? "Seller"}
              </span>{" "}
              (Seller)
              {productTitle ? ` · ${productTitle}` : ""}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-ink-soft transition-colors hover:bg-paper hover:text-ink cursor-pointer"
            aria-label="Close"
          >
            <X className="size-5" />
          </button>
        </div>

        {error && <Alert tone="error">{error}</Alert>}

        <div className="flex-1 min-h-[200px] overflow-y-auto flex flex-col gap-3 pr-1">
          {loading ? (
            <div className="flex h-48 items-center justify-center">
              <span className="text-xs text-ink-faint">
                Loading conversation...
              </span>
            </div>
          ) : !messages || messages.length === 0 ? (
            <div className="flex h-48 flex-col items-center justify-center gap-2 text-ink-faint">
              <MessageCircleMore className="size-8 opacity-40" />
              <span className="text-sm">No messages have been sent yet.</span>
            </div>
          ) : (
            messages.map((msg) => {
              const isReporter = msg.sender === reporter.id;
              const senderTag = isReporter ? `Reporter` : `Seller`;

              return (
                <div
                  key={msg.id}
                  className={`flex flex-col ${
                    isReporter ? "items-end" : "items-start"
                  }`}
                >
                  <span
                    className={`text-[11px] font-medium mb-1 ${
                      isReporter ? "text-brand" : "text-ink-soft"
                    }`}
                  >
                    {senderTag}
                  </span>
                  <div
                    className={`max-w-[80%] rounded-2xl ${
                      msg.type === "image"
                        ? "overflow-hidden p-1"
                        : "px-3.5 py-2 text-sm leading-relaxed"
                    } ${
                      isReporter
                        ? "bg-brand-tint text-ink border border-brand/20 rounded-tr-sm"
                        : "bg-paper text-ink border border-line rounded-tl-sm"
                    }`}
                  >
                    {msg.type === "image" ? (
                      <ImageContainer
                        src={msg.text}
                        alt="Shared image"
                        className="max-h-60 rounded-lg object-contain"
                      />
                    ) : (
                      <p className="whitespace-pre-wrap break-words">
                        {msg.text}
                      </p>
                    )}
                  </div>
                  <span className="text-[10px] text-ink-faint tabular-nums mt-0.5">
                    {formatDate(msg.created_at)}
                  </span>
                </div>
              );
            })
          )}
        </div>

        <div className="flex justify-end border-t border-line pt-3">
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
        </div>
      </div>
    </div>
  );
}

function ReportedListing({ product }: { product: ReportedProduct }) {
  const body = (
    <>
      <ImageContainer
        src={product.cover}
        alt=""
        className="size-32 shrink-0 rounded-lg border border-line object-cover"
      />
      <span className="flex min-w-0 flex-1 flex-col gap-1">
        <span className="flex items-center gap-2 text-lg font-bold tabular-nums text-ink">
          {product.title}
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
        </span>
        <Link
          to={`/users/${product.seller.username}`}
          className="text-md font-light tabular-nums text-ink hover:underline"
        >
          @{product.seller.display_name}
        </Link>
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-sm font-medium tabular-nums text-ink">
            {formatMoney(product.price, true)}
          </span>
          <span className="text-xs text-ink-faint">
            {product.category.name} · {CONDITION_LABELS[product.condition]}
          </span>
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

function caseOf(
  product: ReportedProduct | null,
  hasOrder: boolean = false,
): TicketCase {
  if (!product || product.is_deleted || product.high_risk_at) return "settled";
  if (product.status === "sold" || hasOrder) return "sold";
  return "live";
}

function settledReason(product: ReportedProduct | null) {
  if (!product) return "is no longer available";
  if (product.removed_by === "seller")
    return "was already deleted by the seller";
  if (product.is_deleted) return "is already off the market";
  return "is already marked high risk";
}

function decisionCopy(
  product: ReportedProduct | null,
  hasOrder: boolean = false,
) {
  const title = product?.title ?? "this listing";
  const kept = {
    approve: "Ignore Tickets",
    approveTitle: "Ignore Tickets",
    approveBody: `Are you sure you want to ignore this ticket? The listing "${title}" will remain active on the marketplace and tickets will be closed.`,
    confirmApprove: "Confirm Ignore Tickets",
    approveNote: "Ignored: Listing kept on marketplace (ticket resolved)",
  };
  const situation = caseOf(product, hasOrder);
  if (situation === "live") {
    return {
      ...kept,
      reject: "Take Down",
      rejectTitle: "Take Down Listing",
      rejectBody: `Are you sure you want to take down? This will immediately take down "${title}", cancel active buyer reservations.`,
      confirmReject: "Confirm Take Down",
      rejectNote: "Take Down: Listing taken down due to violation",
    };
  }
  if (situation === "sold") {
    return {
      ...kept,
      reject: "Refund",
      rejectTitle: "Refund Buyer",
      rejectBody: `"${title}" has already sold or been ordered. Do you want to issue a refund?`,
      confirmReject: "Confirm Refund",
      rejectNote: "Refunded: Refunded buyer",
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

interface RefundModalProps {
  group: GroupedReport;
  order: AdminReportOrder;
  busy: boolean;
  onClose: () => void;
  onConfirm: (amount: number, note?: string) => Promise<void>;
}

function RefundModal({
  group,
  order,
  busy,
  onClose,
  onConfirm,
}: RefundModalProps) {
  const productPrice = Number(order.price) || 0;
  const deliveryFee = Number(order.delivery_fee) || 0;
  const orderWorth = Number(order.total) || productPrice + deliveryFee;

  const [amountStr, setAmountStr] = useState(orderWorth.toFixed(2));
  const [note, setNote] = useState("");

  const amountNum = parseFloat(amountStr);
  const isValid = !isNaN(amountNum) && amountNum > 0 && amountNum <= orderWorth;
  const feeRefund = isValid ? Math.round(amountNum * 5) / 100 : 0;
  const buyerCredit = isValid
    ? Math.round((amountNum + feeRefund) * 100) / 100
    : 0;
  const sellerPayout =
    isValid && order.status === "paid"
      ? Math.max(0, Math.round((orderWorth - amountNum) * 100) / 100)
      : 0;
  const platformRetained = isValid
    ? Math.max(0, Math.round((orderWorth - amountNum) * 5) / 100)
    : 0;

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape" && !busy) {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [busy, onClose]);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/20 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !busy) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="refund-modal-title"
        className="w-full max-w-lg animate-rise rounded-2xl border border-line bg-paper p-6 shadow-2xl flex flex-col gap-4 text-ink"
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h3
              id="refund-modal-title"
              className="text-lg font-bold tracking-tight text-ink"
            >
              Issue Order Refund
            </h3>
            <p className="text-xs text-ink-soft">
              Nominate a refund amount for{" "}
              {group.product?.title || "this listing"}.
            </p>
          </div>
          <button
            type="button"
            disabled={busy}
            onClick={onClose}
            className="rounded-lg p-1 text-ink-faint hover:bg-surface hover:text-ink transition-colors cursor-pointer"
          >
            <X className="size-5" />
          </button>
        </div>

        {/* Order Worth Details */}
        <div className="rounded-xl border border-line bg-surface p-3.5 flex flex-col gap-2.5 text-xs">
          <div className="flex items-center justify-between">
            <span className="text-ink-soft">Order</span>
            <span className="font-mono font-medium text-ink">
              #{order.number}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-ink-soft">Order Status</span>
            <span className="font-semibold uppercase tracking-wider text-[11px] text-brand bg-brand-tint px-2 py-0.5 rounded-md">
              {order.status}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-ink-soft">Price & Delivery</span>
            <span className="font-medium text-ink">
              {formatMoney(productPrice, true)} (product) +{" "}
              {formatMoney(deliveryFee, true)} (delivery)
            </span>
          </div>
          <div className="border-t border-line pt-2 flex items-center justify-between text-sm font-semibold">
            <span className="text-ink">Total Order Worth</span>
            <span className="text-base font-bold text-ink">
              {formatMoney(orderWorth, true)}
            </span>
          </div>
          <p className="text-[11px] text-ink-faint">
            * Excluding the 5% service fee charged at checkout. Buyer originally
            paid {formatMoney(orderWorth * 1.05, true)}.
          </p>
        </div>

        {/* Refund Nomination Input */}
        <div className="flex flex-col gap-2">
          <label className="text-xs font-semibold uppercase tracking-wider text-ink-soft">
            Nominated Refund Amount ($0.01 – {formatMoney(orderWorth, true)})
          </label>
          <div className="relative">
            <span className="absolute left-3 top-1/2 -translate-y-1/2 text-sm font-semibold text-ink-soft">
              $
            </span>
            <input
              type="number"
              step="0.01"
              min="0.01"
              max={orderWorth}
              value={amountStr}
              onChange={(e) => setAmountStr(e.target.value)}
              className="w-full rounded-xl border border-line bg-paper pl-8 pr-3 py-2 text-base font-semibold text-ink outline-none transition-colors focus:border-brand"
              placeholder="0.00"
            />
          </div>

          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setAmountStr(orderWorth.toFixed(2))}
              className="rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink-soft hover:text-ink hover:border-line-strong transition-colors cursor-pointer"
            >
              Full (100%)
            </button>
            <button
              type="button"
              onClick={() => setAmountStr((orderWorth * 0.5).toFixed(2))}
              className="rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink-soft hover:text-ink hover:border-line-strong transition-colors cursor-pointer"
            >
              50% Partial
            </button>
            <button
              type="button"
              onClick={() => setAmountStr((orderWorth * 0.25).toFixed(2))}
              className="rounded-lg border border-line bg-surface px-2.5 py-1 text-xs font-medium text-ink-soft hover:text-ink hover:border-line-strong transition-colors cursor-pointer"
            >
              25% Partial
            </button>
          </div>

          {!isValid && amountStr && (
            <p className="text-xs text-flag font-medium">
              Refund amount must be between $0.01 and{" "}
              {formatMoney(orderWorth, true)}.
            </p>
          )}
        </div>

        {/* Live Calculation Distribution */}
        {isValid && (
          <div className="rounded-xl border border-line bg-surface/70 p-3.5 flex flex-col gap-2 text-xs">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-ink-soft">
              Settlement Breakdown
            </span>
            <div className="flex items-center justify-between">
              <span className="text-ink-soft">Nominated refund amount:</span>
              <span className="font-semibold text-ink">
                {formatMoney(amountNum, true)}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-ink-soft">+ 5% Service fee refund:</span>
              <span className="font-semibold text-emerald-600">
                +{formatMoney(feeRefund, true)}
              </span>
            </div>
            <div className="flex items-center justify-between border-t border-line/60 pt-1.5 font-medium">
              <span className="text-ink font-semibold">
                Buyer Balance Increase:
              </span>
              <span className="font-bold text-sm text-emerald-600">
                +{formatMoney(buyerCredit, true)}
              </span>
            </div>

            {order.status === "paid" && (
              <div className="flex items-center justify-between border-t border-line/60 pt-1.5">
                <span className="text-ink-soft">
                  Seller Payout Remainder ({formatMoney(orderWorth, true)} -{" "}
                  {formatMoney(amountNum, true)}):
                </span>
                <span className="font-bold text-sm text-brand">
                  +{formatMoney(sellerPayout, true)}
                </span>
              </div>
            )}

            <div className="flex items-center justify-between border-t border-line/60 pt-1.5 text-ink-faint">
              <span>Platform Keeps (remaining 5% fees):</span>
              <span className="font-mono text-ink-soft">
                {formatMoney(platformRetained, true)}
              </span>
            </div>
          </div>
        )}

        {/* Optional Resolution Note */}
        <div className="flex flex-col gap-1.5">
          <label className="text-xs font-semibold uppercase tracking-wider text-ink-soft">
            Resolution Note (Optional)
          </label>
          <textarea
            rows={2}
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder={`Refund of $${isValid ? amountNum.toFixed(2) : "0.00"} (+fee refund) issued to buyer...`}
            className="w-full rounded-xl border border-line bg-paper p-2.5 text-xs text-ink outline-none transition-colors focus:border-brand resize-none"
          />
        </div>

        {/* Modal Actions */}
        <div className="flex items-center justify-end gap-2 border-t border-line pt-3">
          <Button variant="ghost" disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button
            variant="danger"
            loading={busy}
            disabled={!isValid || busy}
            onClick={() => onConfirm(amountNum, note)}
          >
            Confirm Refund{" "}
            {isValid ? `(${formatMoney(buyerCredit, true)})` : ""}
          </Button>
        </div>
      </div>
    </div>
  );
}
