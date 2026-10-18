import { useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { Report, User } from "../lib/api";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import { ListEmpty, ListSkeleton } from "../components/ListPlaceholder";
import { REPORT_BADGE, REPORT_STATUS_STYLES } from "../lib/report";
import { formatDate } from "../lib/product";

export function Reports() {
  const navigate = useNavigate();
  const { user, loaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useDocumentTitle("Your reports");

  const [rows, setRows] = useState<Report[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    if (loaded && user === null) {
      navigate(loginPath(window.location.pathname), { replace: true });
    }
  }, [loaded, user, navigate]);

  useEffect(() => {
    const controller = new AbortController();
    api
      .reports(controller.signal)
      .then(setRows)
      .catch((error) => {
        if (controller.signal.aborted) return;
        setRows([]);
        if (error instanceof ApiError && error.status !== 403)
          setProblem(error.message);
      });
    return () => controller.abort();
  }, []);

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-5 px-5 py-8 sm:px-8">
      <BackLink />
      <h1 className="text-2xl font-semibold tracking-tight text-ink">
        Your reports
      </h1>

      {problem && <Alert tone="error">{problem}</Alert>}

      {rows === null ? (
        <ListSkeleton rows={2} />
      ) : rows.length === 0 ? (
        <ListEmpty>
          <h2 className="text-lg font-semibold tracking-tight text-ink">
            Nothing reported
          </h2>
          <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
            If a listing looks wrong, the exclamation button on its page sends
            it to an administrator.
          </p>
          <Link to="/products" className="mt-5 inline-block">
            <Button>Browse listings</Button>
          </Link>
        </ListEmpty>
      ) : (
        <ul className="stagger flex flex-col gap-3">
          {rows.map((report) => (
            <li
              key={report.id}
              className="flex flex-col gap-2 rounded-2xl border border-line bg-surface p-4"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="flex min-w-0 flex-col gap-0.5">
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
                    {report.reason_label} · {formatDate(report.created_at)}
                  </span>
                </div>
                <span
                  className={`${REPORT_BADGE} ${REPORT_STATUS_STYLES[report.status] ?? ""}`}
                >
                  {report.status_label}
                </span>
              </div>

              <p className="text-sm leading-relaxed text-ink-soft">
                {report.detail || (
                  <span className="text-ink-faint italic">
                    You did not add a description.
                  </span>
                )}
              </p>

              {report.order_number && (
                <p className="text-xs text-ink-soft">
                  Order {report.order_number} ·{" "}
                  {report.order_status === "under_review"
                    ? "Completion paused"
                    : report.order_status}
                  {report.order_completion_due_at &&
                    ` · Completion due ${new Date(report.order_completion_due_at).toLocaleString()}`}
                </p>
              )}
              {report.resolution_note && (
                <p className="rounded-xl border border-line bg-paper px-3 py-2 text-xs leading-relaxed text-ink-soft">
                  <span className="font-medium text-ink">Outcome: </span>
                  {report.resolution_note}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </main>
  );
}
