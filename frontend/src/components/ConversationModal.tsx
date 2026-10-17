import { useEffect, useState } from "react";
import { MessageCircleMore, X } from "lucide-react";

import { Alert } from "./Alert";
import { ImageContainer } from "./ImageContainer";
import { ApiError, api } from "../lib/api";
import type { AdminParty, Message, PeerReviewMessage } from "../lib/api";
import { formatDate } from "../lib/product";

export interface ConversationModalProps {
  conversationId?: number;
  messages?: (PeerReviewMessage | Message)[] | null;
  reporter?: AdminParty | { id?: number; username?: string };
  onClose: () => void;
}

export function ConversationModal({
  conversationId,
  messages: initialMessages,
  reporter,
  onClose,
}: ConversationModalProps) {
  const [fetchedMessages, setFetchedMessages] = useState<Message[] | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);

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
    if (initialMessages !== undefined || !conversationId) {
      return;
    }

    let active = true;
    api
      .messages(conversationId)
      .then((data) => {
        if (active) setFetchedMessages(data);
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
  }, [conversationId, initialMessages]);

  const messages =
    initialMessages !== undefined ? initialMessages : fetchedMessages;
  const loading = messages === null && !error;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4 backdrop-blur-sm animate-rise">
      <div className="flex w-full max-w-6xl flex-col gap-4 rounded-2xl border border-line bg-surface p-6 shadow-xl max-h-[85vh]">
        <div className="flex items-start justify-between gap-3 border-b border-line pb-3">
          <div className="flex flex-col gap-1 min-w-0">
            <div className="flex items-center gap-2">
              <MessageCircleMore className="size-5 text-brand shrink-0" />
              <h3 className="text-base font-semibold text-ink">
                Conversation History
              </h3>
            </div>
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
              const isReporter =
                "sender_role" in msg
                  ? msg.sender_role === "reporter"
                  : reporter?.id !== undefined
                    ? msg.sender === reporter.id
                    : false;

              const senderTag = isReporter ? "Reporter" : "Seller";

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
      </div>
    </div>
  );
}
