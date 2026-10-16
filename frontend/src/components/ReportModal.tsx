import { useEffect, useState } from "react";
import { CircleAlert, X } from "lucide-react";
import { Alert } from "./Alert";
import { Button } from "./Button";
import { Select } from "./Select";
import { REPORT_REASONS } from "../lib/report";
import { ApiError, api } from "../lib/api";
import { useToast } from "../contexts/ToastContext";

export interface ReportModalProps {
  productId: number;
  productTitle?: string;
  orderId?: number | string;
  orderNumber?: string;
  isOpen?: boolean;
  onClose: () => void;
  onSuccess?: () => void;
}

export function ReportModal({
  productId,
  productTitle,
  orderId,
  orderNumber,
  isOpen = true,
  onClose,
  onSuccess,
}: ReportModalProps) {
  const { addToast } = useToast();
  const [reportReason, setReportReason] = useState(REPORT_REASONS[0].value);
  const [reportDetail, setReportDetail] = useState("");
  const [reportProblem, setReportProblem] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape" && !reportBusy) {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose, reportBusy]);

  if (!isOpen) return null;

  async function submitReport() {
    if (reportReason === "other" && !reportDetail.trim()) {
      setReportProblem(
        'Please tell us what is wrong when you pick "Something else".',
      );
      return;
    }

    setReportBusy(true);
    setReportProblem(null);
    try {
      await api.reportProduct({
        product_id: productId,
        reason: reportReason,
        detail: reportDetail.trim(),
        ...(orderId !== undefined && orderId !== null
          ? { order_id: orderId }
          : {}),
      });
      addToast({
        message: "Thanks for reporting. This report will be reviewed.",
        tone: "success",
      });
      onSuccess?.();
      onClose();
    } catch (error) {
      setReportProblem(
        error instanceof ApiError
          ? error.message
          : "Could not send that report.",
      );
    } finally {
      setReportBusy(false);
    }
  }

  const isOrder = orderId !== undefined && orderId !== null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/20 p-4 backdrop-blur-xs"
      onClick={(e) => {
        if (e.target === e.currentTarget && !reportBusy) {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="report-modal-title"
        className="w-full max-w-md animate-rise rounded-2xl border border-line bg-paper p-6 shadow-2xl flex flex-col gap-4"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-flag-tint text-flag">
              <CircleAlert className="size-5" />
            </div>
            <div className="flex flex-col gap-0.5">
              <h3
                id="report-modal-title"
                className="text-lg font-semibold tracking-tight text-ink"
              >
                {isOrder ? "Report this order" : "Report this listing"}
              </h3>
              {isOrder && (
                <span className="text-xs font-medium text-ink-soft">
                  Order #{orderNumber || orderId}
                </span>
              )}
              {productTitle && (
                <p className="line-clamp-1 text-xs text-ink-soft">
                  {productTitle}
                </p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={reportBusy}
            className="rounded-lg p-1 text-ink-soft transition-colors hover:bg-surface hover:text-ink cursor-pointer"
            aria-label="Close"
          >
            <X className="size-5" />
          </button>
        </div>

        {reportProblem && <Alert tone="error">{reportProblem}</Alert>}

        <label className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-ink-soft">Reason</span>
          <Select
            value={reportReason}
            onChange={setReportReason}
            options={REPORT_REASONS}
            ariaLabel="Reason for reporting"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-ink-soft">
            What is wrong?{" "}
            {reportReason === "other" ? "(required)" : "(optional)"}
          </span>
          <textarea
            rows={3}
            maxLength={500}
            value={reportDetail}
            onChange={(event) => setReportDetail(event.target.value)}
            placeholder="Detailed descriptions."
            className="resize-none rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink transition-[border-color,box-shadow] duration-200 focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none"
          />
        </label>

        <span className="text-xs">
          By submitting the report, you consent to share the conversation
          between you and the seller (if applicable) to the decision takers.
        </span>

        <div className="mt-2 flex flex-wrap justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={reportBusy}>
            Cancel
          </Button>
          <Button variant="danger" loading={reportBusy} onClick={submitReport}>
            Send report
          </Button>
        </div>
      </div>
    </div>
  );
}
