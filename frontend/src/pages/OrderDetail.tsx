import { OrderCompletionTimer } from "../components/OrderCompletionTimer";
import { useEffect, useState } from "react";
import {
  Link,
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { Order, User } from "../lib/api";
import { useBadges } from "../lib/badges";
import { useToast } from "../contexts/ToastContext";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import {
  ORDER_BADGE,
  ORDER_STATUS_STYLES,
  formatCountdown,
  useCountdown,
  useOrderUpdates,
} from "../lib/orders";
import { formatDateTime, formatMoney } from "../lib/product";
import { Modal } from "../components/Modal";
import { ReportModal } from "../components/ReportModal";
import { ArrowRight, MessageCircleMore, Star } from "lucide-react";
import { CategoryChip } from "../components/CategoryChip.tsx";
import { Avatar } from "../components/Avatar.tsx";
import * as React from "react";
import { ImageContainer } from "../components/ImageContainer.tsx";

const CLOSED_NOTES: Record<string, string> = {
  under_review:
    "Payment is secured. Completion and fund release are paused until all associated tickets are resolved.",
  paid: "Payment is secured. Arrange the handover directly.",
  completed: "Order is completed and funds have been released.",
  refunded: "This order has been refunded.",
  cancelled:
    "This reservation was cancelled, so the listing went back on the market.",
  expired: "The payment window closed, so the listing went back on the market.",
};

export function OrderDetail() {
  const { number } = useParams();
  const orderUpdates = useOrderUpdates(number);
  const navigate = useNavigate();
  const location = useLocation();
  const { setOrders } = useBadges();
  const { addToast } = useToast();

  const justCreated = Boolean(
    (location.state as { justCreated?: boolean } | null)?.justCreated,
  );

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();
  const [order, setOrder] = useState<Order | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [paying, setPaying] = useState(false);

  useDocumentTitle(number ? `Order ${number}` : "Order");

  useEffect(() => {
    if (authLoaded && user === null) {
      navigate(loginPath(`/orders/${number ?? ""}`), { replace: true });
    }
  }, [authLoaded, user, navigate, number]);

  useEffect(() => {
    if (!number) return;
    const controller = new AbortController();
    api
      .order(number, controller.signal)
      .then((body) => setOrder(body))
      .catch((error) => {
        if (controller.signal.aborted) return;
        if (error instanceof ApiError && error.status === 404) {
          setFailure(
            "That order does not exist, or it belongs to someone else.",
          );
        } else if (error instanceof ApiError && error.status !== 403) {
          setFailure(error.message);
        }
      });
    return () => controller.abort();
  }, [number, orderUpdates]);

  const pending = order?.status === "pending";
  const remaining = useCountdown(order?.expires_at ?? null, pending);

  useEffect(() => {
    if (!pending || remaining > 0 || !number) return;
    api
      .order(number)
      .then((body) => setOrder(body))
      .catch(() => undefined);
  }, [pending, remaining, number]);

  useEffect(() => {
    if (justCreated && pending && order) {
      addToast({
        message: `Reserved. ${order.product.title} is held for you.`,
        tone: "success",
      });
      navigate(".", { replace: true, state: {} });
    }
  }, [justCreated, pending, order, navigate, addToast]);

  function syncCount() {
    api
      .openOrderCount()
      .then((body) => setOrders(body.count))
      .catch(() => undefined);
  }

  async function cancelOrder() {
    setBusy(true);
    try {
      setOrder(await api.cancelOrder(order!.number));
      syncCount();
      setCancelling(false);
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not cancel your order.",
        tone: "error",
      });
      if (number)
        api
          .order(number)
          .then(setOrder)
          .catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function completeOrderAction() {
    setBusy(true);
    try {
      setOrder(await api.completeOrder(order!.number));
      setCompleting(false);
      addToast({
        message: "Order completed successfully.",
        tone: "success",
      });
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not complete your order.",
        tone: "error",
      });
      if (number)
        api
          .order(number)
          .then(setOrder)
          .catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  async function handlePay() {
    setPaying(true);
    try {
      const { url } = await api.checkoutSession(order!.number);
      window.location.href = url;
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError
            ? error.message
            : "Could not initiate payment.",
        tone: "error",
      });
      setPaying(false);
    }
  }

  const [contactBusy, setContactBusy] = useState(false);

  async function contactOtherParty(event: React.MouseEvent<HTMLButtonElement>) {
    event.preventDefault();
    setContactBusy(true);
    try {
      const conv = await api.startConversation(
        order!.product.id,
        order!.buyer.id,
      );
      navigate(`/messages?c=${conv.id}`);
    } catch (error) {
      addToast({
        message:
          error instanceof ApiError ? error.message : "Could not open chat.",
        tone: "error",
      });
    } finally {
      setContactBusy(false);
    }
  }

  if (failure) {
    return (
      <>
        {" "}
        <main className="mx-auto flex max-w-2xl flex-col gap-4 px-5 py-8 sm:px-8">
          <BackLink />
          <Alert tone="error">{failure}</Alert>
          <Link to="/orders">
            <Button variant="ghost">Back to orders</Button>
          </Link>
        </main>
      </>
    );
  }

  if (order === null) {
    return (
      <>
        {" "}
        <main className="mx-auto flex max-w-2xl flex-col gap-4 px-5 py-8 sm:px-8">
          <div className="h-40 animate-pulse rounded-2xl border border-line bg-surface" />
          <div className="h-24 animate-pulse rounded-2xl border border-line bg-surface" />
        </main>
      </>
    );
  }

  const buyer = order.role === "buyer";
  const fee = order.delivery_fee === null ? null : Number(order.delivery_fee);

  return (
    <>
      <main className="mx-auto flex max-w-2xl flex-col gap-4 px-5 py-8 sm:px-8">
        <BackLink />

        <section className="flex animate-rise flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex flex-col gap-1">
              <span className="text-xs font-medium tracking-wide text-ink-soft uppercase">
                Order number
              </span>
              <h1 className="font-mono text-xl font-semibold tracking-wider text-ink">
                {order.number}
              </h1>
            </div>
            <span
              className={`${ORDER_BADGE} ${ORDER_STATUS_STYLES[order.status] ?? ""}`}
            >
              {order.status_label}
            </span>
          </div>

          {pending ? (
            <div className="flex flex-wrap items-baseline gap-2 rounded-xl border border-warn/30 bg-warn-tint px-4 py-3">
              <span className="font-mono text-2xl font-semibold tabular-nums text-warn-dark">
                {formatCountdown(remaining)}
              </span>
              <span className="text-sm text-ink-soft">left to pay</span>
            </div>
          ) : (
            <p className="text-sm leading-relaxed text-ink-soft">
              {CLOSED_NOTES[order.status]}
            </p>
          )}

          <OrderCompletionTimer order={order} />
          <dl className="flex flex-col gap-2 text-sm">
            <Row label="Placed">{formatDateTime(order.created_at)}</Row>
            <Row label="Item price">{formatMoney(order.price, true)}</Row>
            {fee !== null && (
              <Row label="Delivery">{formatMoney(fee, true)}</Row>
            )}
            {buyer && (
              <Row label="Service Surcharge (5%)">
                {formatMoney(Number(order.total) * 0.05, true)}
              </Row>
            )}
            {Number(order.refunded_amount) > 0 && (
              <Row label="Refunded to buyer balance">
                <span className="font-semibold text-brand-dark">
                  -{formatMoney(order.refunded_amount, true)}
                </span>
              </Row>
            )}
            {order.shipping_address && (
              <Row label="Shipping Address">
                <span className="whitespace-pre-line">
                  {order.shipping_address}
                </span>
              </Row>
            )}
            <div className="mt-1 flex items-center justify-between border-t border-line pt-2">
              <dt className="font-medium text-ink">
                {Number(order.refunded_amount)
                  ? "Total (After Refund)"
                  : "Total"}
              </dt>
              <dd className="text-lg font-semibold text-ink">
                {formatMoney(
                  (buyer ? Number(order.total) * 1.05 : Number(order.total)) -
                    Number(order.refunded_amount),
                  true,
                )}
              </dd>
            </div>
          </dl>
        </section>

        <div className="rounded-2xl border border-line bg-surface">
          <Link
            to={`/products/${order.product.id}`}
            className="flex animate-rise items-center gap-4 p-3 hover:scale-[1.01] transition-transform duration-300"
          >
            <ImageContainer
              src={order.product.cover}
              alt={order.product.title}
              className="size-16 rounded-xl"
            />
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="truncate text-md font-medium text-ink">
                {order.product.title}
              </span>
              <span>
                <CategoryChip
                  slug={order.product.category.slug}
                  name={order.product.category.name}
                />
              </span>
            </div>
          </Link>
          <div className="border-b border-line" />
          <Link
            to={`/users/${order.seller.username}`}
            className="flex animate-rise items-center gap-4 p-3 w-full hover:scale-[1.01] transition-transform duration-300"
          >
            <Avatar
              name={
                order.product.seller.display_name ||
                order.product.seller.username
              }
            />
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="truncate text-md text-ink">
                {order.seller.display_name || order.seller.username}
              </span>
              <span className="truncate text-xs w-fit text-brand-dark bg-brand-tint rounded-lg px-2 py-0.5">
                {buyer ? "seller" : "buyer"}
              </span>
            </div>

            <button
              onClick={contactOtherParty}
              disabled={contactBusy}
              className="flex ml-auto size-10 shrink-0 items-center justify-center rounded-xl cursor-pointer bg-brand/10 hover:scale-110 transition-transform duration-300"
            >
              <MessageCircleMore className="size-5 text-brand" />
            </button>
          </Link>
        </div>

        {buyer &&
          (order.status === "completed" || order.status === "refunded") && (
            <SellerRatingSection
              key={order.rating?.id ?? "unrated"}
              order={order}
              onOrderUpdated={setOrder}
            />
          )}

        {pending && (
          <section className="flex flex-wrap gap-2 justify-between">
            <Button variant="danger" onClick={() => setCancelling(true)}>
              Cancel Reservation
            </Button>

            {buyer && (
              <Button onClick={handlePay} disabled={paying}>
                {paying ? (
                  "Redirecting..."
                ) : (
                  <>
                    Pay with Stripe
                    <ArrowRight className="w-4 h-4" />
                  </>
                )}
              </Button>
            )}
          </section>
        )}

        {order.status === "paid" && buyer && (
          <section className="flex flex-wrap gap-2 justify-between">
            <Button variant="ghost" onClick={() => setReporting(true)}>
              Report This Order
            </Button>

            <Button onClick={() => setCompleting(true)}>
              Confirm received
            </Button>
          </section>
        )}

        {cancelling && (
          <Modal
            onClose={() => setCancelling(false)}
            title="Cancel Reservation"
            content="Are you sure you want to cancel this reservation? The item will be available in the market again."
            footer={
              <>
                <Button variant="ghost" onClick={() => setCancelling(false)}>
                  Keep it
                </Button>
                <Button variant="danger" onClick={cancelOrder} loading={busy}>
                  Confirm
                </Button>
              </>
            }
          />
        )}

        {completing && (
          <Modal
            onClose={() => setCompleting(false)}
            title="Confirm Received"
            content="Are you sure you want to complete this order? The funds will be released to the seller, and this action cannot be undone."
            footer={
              <>
                <Button variant="ghost" onClick={() => setCompleting(false)}>
                  Cancel
                </Button>
                <Button
                  variant="primary"
                  onClick={completeOrderAction}
                  loading={busy}
                >
                  Confirm
                </Button>
              </>
            }
          />
        )}

        {reporting && (
          <ReportModal
            productId={order.product.id}
            productTitle={order.product.title}
            orderId={order.id}
            orderNumber={order.number}
            onClose={() => setReporting(false)}
            onSuccess={() => {
              api
                .order(order.number)
                .then(setOrder)
                .catch(() => undefined);
            }}
          />
        )}
      </main>
    </>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between gap-3">
      <dt className="text-ink-soft">{label}</dt>
      <dd className="text-ink">{children}</dd>
    </div>
  );
}

function SellerRatingSection({
  order,
  onOrderUpdated,
}: {
  order: Order;
  onOrderUpdated: (updated: Order) => void;
}) {
  const { addToast } = useToast();
  const existing = order.rating;
  const [isEditing, setIsEditing] = useState(false);
  const [score, setScore] = useState<number>(existing?.score ?? 0);
  const [hoverScore, setHoverScore] = useState<number>(0);
  const [comment, setComment] = useState<string>(existing?.comment ?? "");
  const [submitting, setSubmitting] = useState(false);

  const sellerName = order.seller.display_name || order.seller.username;

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (score < 1 || score > 5) return;
    setSubmitting(true);
    try {
      const updated = await api.rateOrder(order.number, {
        score,
        comment: comment.trim(),
      });
      onOrderUpdated(updated);
      setIsEditing(false);
      addToast({
        message: existing
          ? "Your rating has been updated."
          : `Thanks for rating ${sellerName}!`,
        tone: "success",
      });
    } catch (err) {
      addToast({
        message:
          err instanceof ApiError ? err.message : "Failed to submit rating.",
        tone: "error",
      });
    } finally {
      setSubmitting(false);
    }
  }

  function handleCancelEdit() {
    setIsEditing(false);
    setScore(existing?.score ?? 0);
    setComment(existing?.comment ?? "");
  }

  const viewOnly = Boolean(existing && !isEditing);
  const displayScore = hoverScore || score;

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-2xl border border-line bg-surface p-5 flex flex-col gap-4"
    >
      <div className="flex flex-col gap-1.5">
        <div className="flex justify-center items-center gap-3 py-2">
          <div
            className="flex items-center gap-1 cursor-pointer"
            onMouseLeave={() => setHoverScore(0)}
          >
            {[1, 2, 3, 4, 5].map((star) => (
              <button
                key={star}
                disabled={viewOnly}
                type="button"
                className="p-0.5 text-ink-faint transition-transform cursor-pointer hover:scale-110 disabled:cursor-not-allowed disabled:hover:scale-100 focus:outline-hidden"
                onMouseEnter={() => setHoverScore(star)}
                onClick={() => setScore(star)}
                aria-label={`${star} star${star > 1 ? "s" : ""}`}
              >
                <Star
                  className={`size-8 transition-colors ${
                    star <= displayScore
                      ? "text-brand fill-brand"
                      : "text-line-strong fill-transparent"
                  }`}
                />
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="flex flex-col gap-1.5">
        <div className="flex justify-between items-center">
          <label
            htmlFor="seller-comment"
            className="text-xs font-medium text-ink"
          >
            Feedback for {sellerName} (optional)
          </label>
          <span className="text-[11px] text-ink-faint tabular-nums">
            {comment.length} / 500
          </span>
        </div>
        <textarea
          id="seller-comment"
          rows={3}
          maxLength={500}
          value={comment}
          disabled={viewOnly}
          onChange={(e) => setComment(e.target.value)}
          placeholder={
            viewOnly
              ? "No comment was made"
              : `How was communication, handover, or punctuality with ${sellerName}?`
          }
          className="w-full rounded-xl border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-faint transition-colors focus:border-brand focus:outline-hidden"
        />
      </div>

      <div
        className={`flex items-center ${isEditing ? "justify-between" : "justify-end"} gap-2 pt-1`}
      >
        {viewOnly ? (
          <Button
            type="button"
            variant="ghost"
            disabled={submitting}
            onClick={() => setIsEditing(true)}
          >
            Edit Review
          </Button>
        ) : (
          <>
            {isEditing && (
              <Button
                type="button"
                variant="ghost"
                disabled={submitting}
                onClick={handleCancelEdit}
              >
                Cancel
              </Button>
            )}
            <Button
              type="submit"
              variant="primary"
              disabled={score === 0 || submitting}
              loading={submitting}
            >
              {existing ? "Update Rating" : "Submit Rating"}
            </Button>
          </>
        )}
      </div>
    </form>
  );
}
