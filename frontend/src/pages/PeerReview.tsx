import { useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import {
  CheckCircle2,
  ChevronRight,
  Gavel,
  MessageCircleMore,
  ShieldAlert,
  ShieldCheck,
  SkipForward,
  ThumbsDown,
  ThumbsUp,
} from "lucide-react";

import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ProductGallery } from "../components/ProductGallery";
import { ConditionMeter } from "../components/ConditionMeter";
import { CategoryChip } from "../components/CategoryChip";
import { ConversationModal } from "../components/ConversationModal";
import { ApiError, api } from "../lib/api";
import type { PeerReviewTicket, PeerVoteResult, User } from "../lib/api";
import { formatDateTime, formatMoney } from "../lib/product";
import { loginPath, useDocumentTitle } from "../lib/navigation";

export function PeerReview() {
  const navigate = useNavigate();
  const { user, loaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useDocumentTitle("Community Review · UniMarket");

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [ticket, setTicket] = useState<PeerReviewTicket | null>(null);
  const [showConversation, setShowConversation] = useState(false);
  const [result, setResult] = useState<PeerVoteResult | null>(null);
  const [userChoice, setUserChoice] = useState<"uphold" | "dismiss" | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (loaded && user === null) {
      navigate(loginPath(window.location.pathname), { replace: true });
    }
  }, [loaded, user, navigate]);

  const fetchNext = () => {
    setLoading(true);
    setError(null);
    setResult(null);
    setUserChoice(null);
    setShowConversation(false);

    api
      .peerReviewNext()
      .then((data) => {
        setTicket(data.ticket);
        setLoading(false);
      })
      .catch((err) => {
        setLoading(false);
        if (err instanceof ApiError && err.status !== 403) {
          setError(err.message);
        } else {
          setError("Failed to load review ticket.");
        }
      });
  };

  useEffect(() => {
    const controller = new AbortController();
    api
      .peerReviewNext(controller.signal)
      .then((data) => {
        setTicket(data.ticket);
        setLoading(false);
      })
      .catch((err) => {
        if (controller.signal.aborted) return;
        setLoading(false);
        if (err instanceof ApiError && err.status !== 403) {
          setError(err.message);
        } else {
          setError("Failed to load review ticket.");
        }
      });
    return () => controller.abort();
  }, []);

  const handleVote = async (decision: "uphold" | "dismiss" | "skip") => {
    if (!ticket || submitting) return;
    setSubmitting(true);
    setError(null);

    try {
      const res = await api.peerReviewVote(ticket.id, decision);
      if (decision === "skip" || res.skipped) {
        // Automatically move to next ticket on skip
        fetchNext();
      } else {
        setUserChoice(decision);
        setResult(res);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Failed to submit review vote.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-4 sm:px-6 lg:px-8">
      <div className="flex flex-col gap-2">
        <BackLink />
        <div className="flex items-center justify-between">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="flex size-9 items-center justify-center rounded-xl bg-brand-tint text-brand-dark shadow-xs">
                <Gavel className="size-5" />
              </span>
              <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
                Community Review
              </h1>
            </div>
            <p className="mt-1 text-sm text-ink-soft">
              Help moderate UniMarket by reviewing reported listings. Votes
              directly decide whether listings remain or are removed.
            </p>
          </div>
        </div>
      </div>

      {error && <Alert tone="error">{error}</Alert>}

      {loading ? (
        <div className="flex min-h-[420px] flex-col items-center justify-center rounded-3xl border border-line bg-surface p-8 text-center shadow-xs">
          <div className="size-10 animate-spin rounded-full border-3 border-brand border-t-transparent" />
          <p className="mt-4 text-sm font-medium text-ink-soft">
            Finding a ticket for you to review...
          </p>
        </div>
      ) : !ticket ? (
        <div className="flex min-h-[420px] flex-col items-center justify-center rounded-3xl border border-line bg-surface p-8 text-center shadow-xs">
          <div className="flex size-16 items-center justify-center rounded-2xl bg-brand-tint text-brand-dark shadow-inner">
            <CheckCircle2 className="size-9" />
          </div>
          <h2 className="mt-5 text-xl font-bold text-ink">All caught up!</h2>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-soft">
            There are currently no listings that require community review. Thank
            you for helping keep our campus marketplace safe!
          </p>
          <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
            <Button onClick={() => fetchNext()} variant="ghost">
              Check again
            </Button>
            <Link to="/products">
              <Button>Browse listings</Button>
            </Link>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 items-start lg:items-stretch gap-8 lg:h-[calc(100vh-14rem)] lg:grid-cols-12">
          {/* Left column: Product details directly on page, scrollable */}
          <div className="lg:col-span-7 flex flex-col gap-5 lg:h-full lg:overflow-y-auto lg:pr-4 lg:pb-4">
            <div className="shrink-0 w-full">
              <ProductGallery
                images={ticket.product.images ?? []}
                title={ticket.product.title}
                aspect="aspect-video"
              />
            </div>

            <div className="flex flex-col gap-3">
              <div className="flex items-start justify-between gap-3">
                <h2 className="text-2xl font-bold tracking-tight text-ink">
                  {ticket.product.title}
                </h2>
                <span className="text-2xl font-extrabold text-brand-dark">
                  {formatMoney(ticket.product.price)}
                </span>
              </div>

              <div className="flex flex-wrap items-center gap-2 text-xs">
                {ticket.product.category && (
                  <CategoryChip
                    slug={ticket.product.category.slug}
                    name={ticket.product.category.name}
                  />
                )}
                {ticket.product.condition && (
                  <ConditionMeter condition={ticket.product.condition} />
                )}
              </div>

              <section className="rounded-2xl border border-line bg-surface p-5 shadow-xs">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-soft mb-2">
                  Description
                </h3>
                <div className="text-sm leading-relaxed text-ink whitespace-pre-line">
                  {ticket.product.description || (
                    <span className="italic text-ink-faint">
                      No description provided by seller.
                    </span>
                  )}
                </div>
              </section>
            </div>
          </div>

          {/* Right column: Report context & voting */}
          <div className="lg:col-span-5 flex flex-col justify-between gap-5 lg:h-full min-h-0">
            <div className="flex flex-1 flex-col min-h-0 gap-4">
              <div className="flex flex-1 flex-col min-h-0 rounded-2xl border border-line bg-surface p-5 shadow-xs">
                <div className="flex items-center gap-2 text-warn shrink-0">
                  <ShieldAlert className="size-5" />
                  <span className="text-xs font-bold uppercase tracking-wider">
                    {ticket.reason_label}
                  </span>
                </div>

                <div className="mt-4 flex flex-1 flex-col min-h-0 border-t border-line/60 pt-3">
                  <div className="flex items-center justify-between shrink-0 mb-1">
                    <span className="text-xs font-semibold text-ink-soft uppercase tracking-wider">
                      Reporter Explanation
                    </span>
                    {ticket.created_at && (
                      <span className="text-[11px] text-ink-faint">
                        Reported {formatDateTime(ticket.created_at)}
                      </span>
                    )}
                  </div>
                  <div className="mt-2 flex-1 min-h-0 max-h-60 lg:max-h-none overflow-y-auto overscroll-contain pr-2">
                    {ticket.detail ? (
                      <p className="text-sm text-ink whitespace-pre-line leading-relaxed">
                        {ticket.detail}
                      </p>
                    ) : (
                      <p className="text-sm italic text-ink-faint">
                        No details provided.
                      </p>
                    )}
                  </div>

                  {ticket.conversation && ticket.conversation.length > 0 && (
                    <div className="mt-3 pt-3 border-t border-line/60 shrink-0">
                      <Button
                        variant="ghost"
                        onClick={() => setShowConversation(true)}
                        full
                        className="flex items-center gap-2 justify-between py-2.5"
                      >
                        <MessageCircleMore className="size-4 text-brand" />
                        <span className="font-semibold text-xs">
                          View Conversation
                        </span>
                        <ChevronRight className="size-4 text-ink-soft" />
                      </Button>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Action / Result section */}
            {result ? (
              <div className="shrink-0 rounded-2xl border border-line bg-surface p-5 shadow-xs flex flex-col gap-4">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-bold uppercase tracking-wider text-ink-soft">
                    Community Consensus
                  </span>
                  {result.resolved && (
                    <span className="inline-flex items-center gap-1 rounded-full border border-brand bg-brand-tint px-2 py-0.5 text-[11px] font-semibold text-brand-dark">
                      <ShieldCheck className="size-3" />
                      Ticket Resolved
                    </span>
                  )}
                </div>

                <div>
                  <div className="flex items-baseline justify-between text-sm">
                    <span className="font-medium text-ink">
                      {result.same_choice_pct}% agreed with your choice
                    </span>
                    <span className="text-xs text-ink-soft">
                      {result.total_votes}{" "}
                      {result.total_votes === 1 ? "vote" : "votes"} cast
                    </span>
                  </div>

                  {/* Proportions Bar */}
                  <div className="mt-2.5 h-3 w-full overflow-hidden rounded-full bg-line flex">
                    <div
                      style={{ width: `${result.same_choice_pct}%` }}
                      className={`h-full transition-all duration-500 ${userChoice === "uphold" ? "bg-flag" : "bg-brand"
                        }`}
                    />
                    <div
                      style={{ width: `${result.opposite_choice_pct}%` }}
                      className="h-full bg-ink-faint/30 transition-all duration-500"
                    />
                  </div>

                  <div className="mt-2 flex justify-between text-[11px] text-ink-soft">
                    <span>
                      Same opinion:{" "}
                      <strong className="text-ink">
                        {result.same_choice_pct}%
                      </strong>
                    </span>
                    <span>
                      Opposite:{" "}
                      <strong className="text-ink">
                        {result.opposite_choice_pct}%
                      </strong>
                    </span>
                  </div>
                </div>

                <Button onClick={() => fetchNext()} full className="mt-2">
                  <span>Next Ticket</span>
                  <ChevronRight className="size-4" />
                </Button>
              </div>
            ) : (
              <div className="flex flex-col gap-3">
                <div className="grid grid-cols-2 gap-2.5">
                  <Button
                    variant="danger"
                    loading={submitting}
                    disabled={submitting}
                    onClick={() => handleVote("uphold")}
                    className="py-3"
                  >
                    <ThumbsDown className="size-4" />
                    <span>Violates Rules</span>
                  </Button>
                  <Button
                    variant="primary"
                    loading={submitting}
                    disabled={submitting}
                    onClick={() => handleVote("dismiss")}
                    className="py-3"
                  >
                    <ThumbsUp className="size-4" />
                    <span>Looks Good</span>
                  </Button>
                </div>
                <Button
                  variant="ghost"
                  disabled={submitting}
                  onClick={() => handleVote("skip")}
                  full
                >
                  <SkipForward className="size-4 text-ink-soft" />
                  <span>Skip this ticket</span>
                </Button>
              </div>
            )}
          </div>
        </div>
      )}

      {showConversation && ticket?.conversation && (
        <ConversationModal
          messages={ticket.conversation}
          onClose={() => setShowConversation(false)}
        />
      )}
    </main>
  );
}
