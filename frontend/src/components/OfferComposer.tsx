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
  const [price, setPrice] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const timeout = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const available =
    conversation.product.status === "available" &&
    !conversation.product.is_deleted;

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
        setSending(false);
        setOpen(false);
        setPrice("");
        setError("");
      }
    });
    return () => {
      unsubscribe();
      clearTimeout(timeout.current);
    };
  }, [conversation.id, conversation.seller.id, subscribe]);

  const valid =
    /^\d+(\.\d{1,2})?$/.test(price) &&
    Number(price) >= 0 &&
    Number(price) <= Number(conversation.product.price);

  return (
    <div className="border-b border-line bg-paper/60 px-6 py-3">
      {!open ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-xs text-ink-soft">
            Agree on a price, right here in your chat.
          </p>
          <Button
            variant="ghost"
            disabled={!available || readyState !== WebSocket.OPEN}
            onClick={() => setOpen(true)}
          >
            <Tag className="size-4" />{" "}
            {available ? "Make a personalised offer" : "Listing unavailable"}
          </Button>
        </div>
      ) : (
        <form
          className="mx-auto max-w-xl"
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
              price: Number(price).toFixed(2),
            });
            timeout.current = setTimeout(() => {
              setSending(false);
              setError(
                "Offer confirmation has not arrived. Check the chat before sending again.",
              );
            }, 10000);
          }}
        >
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-sm font-semibold">
                <Tag className="size-4 text-brand-dark" /> A price just for this
                buyer
              </h2>
              <p className="mt-1 text-xs text-ink-soft">
                Only{" "}
                {conversation.buyer.display_name || conversation.buyer.username}{" "}
                can use this offer.
              </p>
            </div>
            <button
              type="button"
              disabled={sending}
              onClick={() => setOpen(false)}
              className="rounded-lg p-1 text-ink-soft hover:bg-surface"
              aria-label="Close offer form"
            >
              <X className="size-4" />
            </button>
          </div>
          <label
            htmlFor={`offer-price-${conversation.id}`}
            className="mt-4 block text-xs font-medium"
          >
            Your offer price (AUD)
          </label>
          <div className="mt-1.5 flex flex-wrap gap-2">
            <div className="flex min-w-36 flex-1 items-center rounded-xl border border-line bg-surface px-3 focus-within:border-brand">
              <span className="text-ink-soft">$</span>
              <input
                id={`offer-price-${conversation.id}`}
                type="number"
                min="0"
                max={conversation.product.price}
                step="0.01"
                required
                autoFocus
                placeholder="0.00"
                value={price}
                disabled={sending}
                onChange={(event) => setPrice(event.target.value)}
                className="w-full bg-transparent px-2 py-2.5 text-lg font-semibold outline-none"
                aria-describedby={`offer-help-${conversation.id}`}
              />
            </div>
            <Button
              type="submit"
              loading={sending}
              disabled={!valid || !available || readyState !== WebSocket.OPEN}
            >
              Send offer
            </Button>
          </div>
          <p
            id={`offer-help-${conversation.id}`}
            className="mt-2 text-xs text-ink-soft"
          >
            Set a price from $0.00 to {formatMoney(conversation.product.price)}.
            Delivery and the usual service surcharge are added at checkout.
          </p>
          <p className="mt-2 flex items-center gap-1.5 text-xs text-brand-dark">
            <Clock3 className="size-3.5" /> Expires 30 minutes after sending.
            The listing stays available until reserved.
          </p>
          {readyState !== WebSocket.OPEN && (
            <p className="mt-2 text-xs text-warn-dark" role="status">
              Reconnecting to chat…
            </p>
          )}
          {error && (
            <p className="mt-2 text-xs text-flag" role="alert">
              {error}
            </p>
          )}
        </form>
      )}
    </div>
  );
}
