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
} from "../lib/orders";
import { formatDateTime, formatMoney } from "../lib/product";
import { Modal } from "../components/Modal";
import { ArrowRight, MessageSquare } from "lucide-react";

const CLOSED_NOTES: Record<string, string> = {
  paid: "Payment is secured. Arrange the handover directly.",
  completed: "Order is completed and funds have been released.",
  cancelled:
    "This reservation was cancelled, so the listing went back on the market.",
  expired: "The payment window closed, so the listing went back on the market.",
};

export function OrderDetail() {
  const { number } = useParams();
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
  }, [number]);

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

  async function contactOtherParty() {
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
  const counterpart = buyer ? order.seller : order.buyer;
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
              <span className="font-mono text-xl font-semibold tracking-wider text-ink">
                {order.number}
              </span>
            </div>
            <span
              className={`${ORDER_BADGE} ${ORDER_STATUS_STYLES[order.status] ?? ""}`}
            >
              {order.status_label}
            </span>
          </div>

          {pending ? (
            <div className="flex flex-wrap items-baseline gap-2 rounded-xl border border-warn/30 bg-warn-tint px-4 py-3">
              <span className="font-mono text-2xl font-semibold tabular-nums text-warn">
                {formatCountdown(remaining)}
              </span>
              <span className="text-sm text-ink-soft">left to pay</span>
            </div>
          ) : (
            <p className="text-sm leading-relaxed text-ink-soft">
              {CLOSED_NOTES[order.status]}
            </p>
          )}

          <dl className="flex flex-col gap-2 text-sm">
            <Row label="Placed">{formatDateTime(order.created_at)}</Row>
            <Row label={buyer ? "Seller" : "Buyer"}>
              {counterpart.display_name || counterpart.username}
            </Row>
            <Row label="Item price">{formatMoney(order.price, true)}</Row>
            {fee !== null && (
              <Row label="Delivery">{formatMoney(fee, true)}</Row>
            )}
            {buyer && (
              <Row label="Service Surcharge (5%)">
                {formatMoney(Number(order.total) * 0.05, true)}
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
              <dt className="font-medium text-ink">Total</dt>
              <dd className="text-lg font-semibold text-ink">
                {formatMoney(
                  buyer ? Number(order.total) * 1.05 : order.total,
                  true,
                )}
              </dd>
            </div>
          </dl>
        </section>

        <Link
          to={`/products/${order.product.id}`}
          className="flex animate-rise items-center gap-4 rounded-2xl border border-line bg-surface
            p-3 transition-[border-color,box-shadow,transform] duration-300 ease-soft
            hover:-translate-y-px hover:border-line-strong
            hover:shadow-[0_8px_24px_-16px_rgb(0_0_0/0.4)]"
        >
          {order.product.cover ? (
            <img
              src={order.product.cover}
              alt=""
              className="size-16 shrink-0 rounded-xl object-cover"
            />
          ) : (
            <div className="size-16 shrink-0 rounded-xl bg-gradient-to-br from-line to-surface" />
          )}
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="truncate text-sm font-medium text-ink">
              {order.product.title}
            </span>
            <span className="text-xs text-ink-soft">View the listing</span>
          </div>
        </Link>

        <button
          onClick={contactOtherParty}
          disabled={contactBusy}
          className="flex animate-rise w-full items-center gap-4 rounded-2xl border border-line bg-surface
            p-4 text-left transition-[border-color,box-shadow,transform] duration-300 ease-soft
            hover:-translate-y-px hover:border-line-strong
            hover:shadow-[0_8px_24px_-16px_rgb(0_0_0/0.4)]
            disabled:opacity-60 disabled:cursor-not-allowed"
        >
          <div className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-brand/10">
            <MessageSquare className="size-5 text-brand" />
          </div>
          <div className="flex min-w-0 flex-col gap-0.5">
            <span className="text-sm font-medium text-ink">
              {contactBusy
                ? "Opening chat..."
                : `Message the ${buyer ? "seller" : "buyer"}`}
            </span>
            <span className="text-xs text-ink-soft">
              {buyer
                ? `Chat with ${order.seller.display_name || order.seller.username}`
                : `Chat with ${order.buyer.display_name || order.buyer.username}`}
            </span>
          </div>
          <ArrowRight className="ml-auto size-4 shrink-0 text-ink-faint" />
        </button>

        {pending && (
          <section className="flex animate-rise flex-col gap-3 rounded-2xl border border-line bg-surface p-5">
            <p className="text-sm leading-relaxed text-ink-soft">
              {buyer
                ? `Pay ${formatMoney(
                    Number(order.total) * 1.05,
                    true,
                  )} to secure your item. If the timer runs out, the listing goes back on the market automatically.`
                : `${counterpart.display_name || counterpart.username} is paying for this item. Cancel if you no longer want to hold it for them.`}
            </p>

            <div className="flex flex-wrap gap-2 justify-between">
              <Button variant="danger" onClick={() => setCancelling(true)}>
                Cancel reservation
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
            </div>
          </section>
        )}

        {order.status === "paid" && buyer && (
          <section className="flex animate-rise flex-col gap-3 rounded-2xl border border-line bg-surface p-5">
            <p className="text-sm leading-relaxed text-ink-soft">
              After you have received the item from the seller, confirm that it
              is in good condition to complete the order and release the funds
              to the seller.
            </p>

            <div className="flex flex-wrap gap-2 justify-end">
              <Button onClick={() => setCompleting(true)}>
                Confirm received
              </Button>
            </div>
          </section>
        )}

        {cancelling && (
          <Modal
            title="Cancel Reservation"
            content="Are you sure you want to cancel this reservation? The item will be available in the market again."
            footer={
              <>
                <Button variant="ghost" onClick={() => setCancelling(false)}>
                  Cancel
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
