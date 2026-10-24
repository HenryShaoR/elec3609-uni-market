import { useEffect, useRef, useState } from "react";
import { Clock3, Tag, X } from "lucide-react";
import type { Conversation } from "../lib/api";
import { formatMoney } from "../lib/product";
import { useSocket } from "../lib/socket";
import { Button } from "./Button";

export function OfferComposer({
  conversation,
}: {
  conversation: Conversation;
}) {
  const { send, subscribe, readyState } = useSocket();
  const [open, setOpen] = useState(false);
  const [price, setPrice] = useState(conversation.product.price);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const sliderRef = useRef<HTMLInputElement>(null);
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const available =
    conversation.product.status === "available" &&
    !conversation.product.is_deleted;
  const originalPrice = Number(conversation.product.price);
  const amount = Number(price);
  const valid =
    /^\d+(\.\d{0,2})?$/.test(price) &&
    Number.isFinite(amount) &&
    amount >= 0 &&
    amount <= originalPrice;
  const sliderValue = Number.isFinite(amount)
    ? Math.min(originalPrice, Math.max(0, amount))
    : 0;
  const percent = originalPrice > 0 ? (sliderValue / originalPrice) * 100 : 0;
  const panelId = `offer-panel-${conversation.id}`;

  function close() {
    setOpen(false);
    triggerRef.current?.focus();
  }

  useEffect(() => {
    if (open) sliderRef.current?.focus({ preventScroll: true });
  }, [open]);

  useEffect(() => {
    const unsubscribe = subscribe((data) => {
      if (data.conversation_id !== conversation.id) return;
      if (data.type === "offer_error") {
        clearTimeout(timeout.current);
        setSending(false);
        setError(Object.values(data.errors).flat().join(" "));
      }
      if (
        data.type === "chat_message" &&
        data.message?.offer &&
        data.message.sender === conversation.seller.id
      ) {
        clearTimeout(timeout.current);
        if (panelRef.current?.contains(document.activeElement)) {
          triggerRef.current?.focus();
        }
        setSending(false);
        setOpen(false);
        setPrice(conversation.product.price);
        setError("");
      }
    });
    return () => {
      unsubscribe();
      clearTimeout(timeout.current);
    };
  }, [
    conversation.id,
    conversation.seller.id,
    conversation.product.price,
    subscribe,
  ]);

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        disabled={!available || sending || readyState !== WebSocket.OPEN}
        onClick={() => (open ? close() : setOpen(true))}
        className={`shrink-0 rounded-xl p-2 transition-colors cursor-pointer disabled:cursor-not-allowed disabled:opacity-40 ${open ? "bg-brand-tint text-brand-dark" : "text-ink-soft hover:bg-surface hover:text-ink"}`}
        title={available ? "Make a personalised offer" : "Listing unavailable"}
        aria-label="Make a personalised offer"
        aria-expanded={open}
        aria-controls={panelId}
      >
        <Tag className="size-5" />
      </button>
      <div
        ref={panelRef}
        id={panelId}
        inert={!open}
        aria-hidden={!open}
        onKeyDown={(event) => {
          if (event.key === "Escape" && !sending) {
            event.preventDefault();
            close();
          }
        }}
        className={`absolute inset-x-0 bottom-full z-20 grid transition-[grid-template-rows,opacity,transform] duration-300 ease-soft motion-reduce:transition-none ${open ? "grid-rows-[1fr] translate-y-0 opacity-100" : "pointer-events-none grid-rows-[0fr] translate-y-3 opacity-0"}`}
      >
        <div className="min-h-0 overflow-hidden">
          <form
            className="max-h-[50dvh] overflow-y-auto rounded-t-2xl border border-line bg-paper px-5 py-4 shadow-[0_-12px_28px_-20px_rgb(0_0_0/0.3)] sm:px-6"
            onSubmit={(event) => {
              event.preventDefault();
              if (
                !valid ||
                sending ||
                !available ||
                readyState !== WebSocket.OPEN
              )
                return;
              setError("");
              setSending(true);
              send({
                type: "create_offer",
                conversation_id: conversation.id,
                price: amount.toFixed(2),
              });
              timeout.current = setTimeout(() => {
                setSending(false);
                setError(
                  "Offer confirmation has not arrived. Check the chat before sending again.",
                );
              }, 10000);
            }}
          >
            <div className="mx-auto max-w-xl space-y-4">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <h2 className="flex items-center gap-2 text-sm font-semibold">
                    <Tag className="size-4 text-brand-dark" /> Personalised
                    offer
                  </h2>
                  <p className="mt-1 text-xs text-ink-soft">
                    A price just for{" "}
                    {conversation.buyer.display_name ||
                      conversation.buyer.username}
                    .
                  </p>
                </div>
                <button
                  type="button"
                  disabled={sending}
                  onClick={close}
                  className="rounded-lg p-1 text-ink-soft hover:bg-surface cursor-pointer"
                  aria-label="Close offer form"
                >
                  <X className="size-4" />
                </button>
              </div>
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <label
                    htmlFor={`offer-price-${conversation.id}`}
                    className="text-xs font-semibold uppercase tracking-wider text-ink-soft"
                  >
                    Offer price (AUD)
                  </label>
                  <span className="font-mono text-xs font-semibold text-brand-dark">
                    {percent.toFixed(0)}% of original
                  </span>
                </div>
                <div className="relative">
                  <span
                    aria-hidden
                    className="absolute left-3 top-1/2 -translate-y-1/2 text-sm font-semibold text-ink-soft"
                  >
                    $
                  </span>
                  <input
                    id={`offer-price-${conversation.id}`}
                    type="number"
                    min="0"
                    max={originalPrice}
                    step="0.01"
                    required
                    value={price}
                    disabled={sending}
                    onChange={(event) => setPrice(event.target.value)}
                    className="w-full rounded-xl border border-line bg-surface py-2 pl-8 pr-3 text-base font-semibold text-ink outline-none transition-colors focus:border-brand"
                    aria-describedby={`offer-help-${conversation.id}`}
                  />
                </div>
                <div className="pt-2">
                  <div className="relative flex h-5 items-center">
                    <span
                      aria-hidden
                      className="absolute inset-x-0 h-2 rounded-full bg-line"
                    />
                    <span
                      aria-hidden
                      className="absolute left-0 h-2 rounded-full bg-brand transition-all duration-75 motion-reduce:transition-none"
                      style={{ width: `${percent}%` }}
                    />
                    <input
                      ref={sliderRef}
                      type="range"
                      min="0"
                      max={originalPrice}
                      step="0.01"
                      value={sliderValue}
                      disabled={sending || originalPrice === 0}
                      onChange={(event) =>
                        setPrice(Number(event.target.value).toFixed(2))
                      }
                      aria-label="Personalised offer price"
                      aria-valuetext={formatMoney(sliderValue.toFixed(2))}
                      aria-describedby={`offer-help-${conversation.id}`}
                      style={{
                        background: `linear-gradient(to right, var(--color-brand) 0%, var(--color-brand) ${percent}%, var(--color-line) ${percent}%, var(--color-line) 100%)`,
                      }}
                      className="relative z-10 h-2 w-full cursor-pointer appearance-none rounded-lg bg-transparent accent-brand disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand"
                    />
                  </div>
                  <div className="mt-1 flex justify-between font-mono text-xs font-semibold text-ink-soft">
                    <span>$0.00</span>
                    <span>{formatMoney(conversation.product.price)}</span>
                  </div>
                </div>
                {!valid && price !== "" && (
                  <p role="alert" className="text-xs text-flag">
                    Choose a price from $0.00 to{" "}
                    {formatMoney(conversation.product.price)} with up to two
                    decimal places.
                  </p>
                )}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex-1 min-w-40 space-y-1">
                  <p className="flex items-center gap-1.5 text-xs text-brand-dark">
                    <Clock3 className="size-3.5" /> Expires in 30 minutes after
                    sending
                  </p>
                  <p
                    id={`offer-help-${conversation.id}`}
                    className="text-xs text-ink-soft"
                  >
                    Delivery and the usual service surcharge are added at
                    checkout.
                  </p>
                </div>
                <Button
                  type="submit"
                  loading={sending}
                  disabled={
                    !valid || !available || readyState !== WebSocket.OPEN
                  }
                >
                  Send offer
                </Button>
              </div>
              {!available && (
                <p className="text-xs text-warn-dark" role="status">
                  This listing is no longer available.
                </p>
              )}
              {readyState !== WebSocket.OPEN && (
                <p className="text-xs text-warn-dark" role="status">
                  Reconnecting to chat…
                </p>
              )}
              {error && (
                <p className="text-xs text-flag" role="alert">
                  {error}
                </p>
              )}
            </div>
          </form>
        </div>
      </div>
    </>
  );
}
