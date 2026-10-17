import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Alert } from "../../components/Alert";
import { Button } from "../../components/Button";
import { ApiError, api } from "../../lib/api";
import type { AdminMember } from "../../lib/api";
import { useDocumentTitle } from "../../lib/navigation";
import { formatDate } from "../../lib/product";
import { useDebounce } from "../../lib/useDebounce";
import { ListEmpty, ListSkeleton } from "../../components/ListPlaceholder";
import { AdminHeading } from "./AdminHeading";

export function AdminUsers() {
  useDocumentTitle("Users · Admin");
  const [problem, setProblem] = useState<string | null>(null);

  return (
    <main className="flex flex-col gap-5 px-5 py-8 sm:px-8">
      <AdminHeading
        title="Users"
        blurb="Every account on UniMarket, and whether it can still trade."
      />
      {problem && <Alert tone="error">{problem}</Alert>}
      <MemberList onProblem={setProblem} />
    </main>
  );
}

function MemberList({
  onProblem,
}: {
  onProblem: (message: string | null) => void;
  onOutcome?: (message: string | null) => void;
}) {
  const [term, setTerm] = useState("");
  const debouncedTerm = useDebounce(term, 250);
  const [rows, setRows] = useState<AdminMember[] | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [busyId, setBusyId] = useState<number | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    api
      .adminMembers(
        debouncedTerm ? `?q=${encodeURIComponent(debouncedTerm)}` : "",
        controller.signal,
      )
      .then(setRows)
      .catch((error) => {
        if (controller.signal.aborted) return;
        setRows([]);
        onProblem(
          error instanceof ApiError ? error.message : "Could not load members.",
        );
      });
    return () => controller.abort();
  }, [debouncedTerm, attempt, onProblem]);

  async function toggle(member: AdminMember) {
    setBusyId(member.id);
    onProblem(null);
    try {
      if (member.is_active) await api.suspendMember(member.id);
      else await api.restoreMember(member.id);
      setAttempt((n) => n + 1);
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
        <ListSkeleton />
      ) : rows.length === 0 ? (
        <ListEmpty>No member matches that.</ListEmpty>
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
                    to={`/admin/listings?seller=${encodeURIComponent(member.username)}`}
                    className="truncate text-sm font-medium text-ink transition-colors duration-200 hover:text-brand-dark"
                    title="View member's listings in Products"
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
                  @{member.username} ·{" "}
                  {member.listing_count > 0 ? (
                    <Link
                      to={`/admin/listings?seller=${encodeURIComponent(member.username)}`}
                      className="underline underline-offset-2 transition-colors duration-200 hover:text-ink"
                    >
                      {member.listing_count} listings
                    </Link>
                  ) : (
                    "no listings"
                  )}{" "}
                  · {member.report_count} reports · joined{" "}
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
