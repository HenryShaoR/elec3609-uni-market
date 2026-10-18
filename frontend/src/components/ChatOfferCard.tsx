import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowRight, Clock3, ShieldCheck, Tag } from "lucide-react";
import { api, type ChatOffer, type Conversation } from "../lib/api";
import { formatMoney } from "../lib/product";
import { Button } from "./Button";

export function ChatOfferCard({
  offer,
  conversation,
  isBuyer,
}: {
  offer: ChatOffer;
  conversation: Conversation;
  isBuyer: boolean;
}) {
  const [now, setNow] = useState(Date.now);
  const [delivery, setDelivery] = useState(!conversation.product.allows_pickup);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const navigate = useNavigate();
  const seconds = Math.max(
    0,
    Math.ceil((Date.parse(offer.expires_at) - now) / 1000),
  );
  const pending = offer.order_status === "pending";
  const paid = ["paid", "under_review", "completed", "refunded"].includes(
    offer.order_status ?? "",
  );
  const available =
    !conversation.product.is_deleted &&
    (conversation.product.status === "available" || pending);
  const usable =
    (offer.status === "active" || pending) && seconds > 0 && available;
  const subtotalCents =
    Math.round(Number(offer.price) * 100) +
    (delivery
      ? Math.round(Number(conversation.product.delivery_fee ?? 0) * 100)
      : 0);
  const surchargeCents = Math.floor((subtotalCents * 5) / 100);
  const totalCents = subtotalCents + surchargeCents;
  const belowMinimum = totalCents > 0 && totalCents < 50;

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  async function checkout() {
    if (!usable || loading) return;
    setLoading(true);
    setError("");
    let orderNumber = offer.order_number;
    try {
      if (!orderNumber) {
        const order = await api.reserveProduct(
          conversation.product.id,
          delivery,
          offer.id,
        );
        orderNumber = order.number;
      }
      const session = await api.checkoutSession(orderNumber);
      window.location.assign(session.url);
    } catch (failure) {
      if (orderNumber) {
        // Keep the reservation recoverable if Stripe is temporarily unavailable.
        navigate(`/orders/${orderNumber}`);
      } else {
        setError(
          failure instanceof Error
            ? failure.message
            : "Could not use this offer. Please try again.",
        );
      }
      setLoading(false);
    }
  }

  return (
    <div className="w-80 max-w-full overflow-hidden rounded-2xl border border-brand/25 bg-surface text-ink shadow-xs">
      <div className="flex items-center gap-2 bg-brand-tint px-4 py-3 text-xs font-semibold text-brand-dark">
        <Tag className="size-4" /> Personalised offer{" "}
        <span className="ml-auto rounded-full bg-surface/80 px-2 py-0.5 text-[10px]">
          {isBuyer ? "JUST FOR YOU" : "ONLY THIS BUYER"}
        </span>
      </div>
      <div className="space-y-3 p-4">
        <p className="text-sm font-medium">{conversation.product.title}</p>
        <div className="flex items-baseline gap-2">
          <span className="text-3xl font-semibold tracking-tight">
            {formatMoney(offer.price)}
          </span>
          <span className="text-sm text-ink-faint line-through">
            {formatMoney(offer.original_price)}
          </span>
        </div>
        <div
          className={`flex items-center gap-1.5 text-xs ${usable ? "text-brand-dark" : "text-ink-soft"}`}
          role="status"
        >
          <Clock3 className="size-3.5" />
          {paid
            ? "Offer accepted"
            : seconds === 0 || offer.status === "expired"
              ? "Offer expired"
              : !usable
                ? "Offer no longer available"
                : `${pending ? "Complete payment in" : "Expires in"} ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`}
        </div>
        {isBuyer && usable && !pending && (
          <>
            <fieldset className="space-y-2 border-t border-line pt-3">
              <legend className="sr-only">Choose pickup or delivery</legend>
              {conversation.product.allows_pickup && (
                <label className="flex cursor-pointer items-center gap-2 text-xs">
                  <input
                    type="radio"
                    name={`offer-method-${offer.id}`}
                    checked={!delivery}
                    onChange={() => setDelivery(false)}
                    disabled={loading}
                    className="accent-brand"
                  />{" "}
                  Face-to-face pickup <span className="ml-auto">Free</span>
                </label>
              )}
              {conversation.product.allows_delivery && (
                <label className="flex cursor-pointer items-center gap-2 text-xs">
                  <input
                    type="radio"
                    name={`offer-method-${offer.id}`}
                    checked={delivery}
                    onChange={() => setDelivery(true)}
                    disabled={loading}
                    className="accent-brand"
                  />{" "}
                  Delivery{" "}
                  <span className="ml-auto">
                    {formatMoney(conversation.product.delivery_fee ?? "0")}
                  </span>
                </label>
              )}
            </fieldset>
            <div className="space-y-1 text-xs text-ink-soft">
              <div className="flex justify-between">
                <span>Service surcharge (5%)</span>
                <span>{formatMoney((surchargeCents / 100).toFixed(2))}</span>
              </div>
              <div className="flex justify-between font-semibold text-ink">
                <span>Total</span>
                <span>{formatMoney((totalCents / 100).toFixed(2))}</span>
              </div>
            </div>
            {belowMinimum && (
              <p className="text-xs text-warn-dark">
                Stripe requires a card payment total of at least A$0.50. Ask for
                a new offer or choose delivery.
              </p>
            )}
          </>
        )}
        {isBuyer && usable && (
          <Button
            full
            loading={loading}
            disabled={!pending && belowMinimum}
            onClick={checkout}
          >
            {pending ? "Continue payment" : "Accept & pay with Stripe"}
            <ArrowRight className="size-4" />
          </Button>
        )}
        {offer.order_number && (
          <Link
            to={`/orders/${offer.order_number}`}
            className="block text-center text-xs font-medium text-brand-dark underline underline-offset-2"
          >
            View order
          </Link>
        )}
        {!isBuyer && usable && (
          <p className="text-xs text-ink-soft">
            {pending
              ? "The buyer has reserved this item. Payment is pending."
              : "Your buyer can accept and pay directly from this offer."}
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-flag">
            {error}
          </p>
        )}
        {usable && (
          <p className="flex items-center gap-1.5 text-[11px] text-ink-faint">
            <ShieldCheck className="size-3.5 shrink-0" /> Complete checkout
            before the offer expires.
          </p>
        )}
      </div>
    </div>
  );
}
