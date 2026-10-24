import { useEffect, useState, useRef, useCallback } from "react";
import {
  Link,
  useSearchParams,
  useOutletContext,
  useNavigate,
} from "react-router-dom";
import {
  Send,
  Image as ImageIcon,
  ShieldAlert,
  CircleAlert,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  ChevronRight,
  UploadCloud,
} from "lucide-react";
import { Avatar } from "../components/Avatar";
import { Button } from "../components/Button";
import { api, type Conversation, type Message, type User } from "../lib/api";
import { useBadges } from "../lib/badges";
import { useSocket } from "../lib/socket";
import { ImageContainer } from "../components/ImageContainer.tsx";
import { formatTime } from "../lib/date";
import { formatMoney } from "../lib/product";
import { useToast } from "../contexts/ToastContext";
import { OfferComposer } from "../components/OfferComposer";
import { ChatOfferCard } from "../components/ChatOfferCard";

export function Messages() {
  const { user } = useOutletContext<{ user: User | null }>();
  const { refresh: refreshBadges } = useBadges();
  const [searchParams] = useSearchParams();

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [messages, setMessages] = useState<Message[]>([]);
  const [pendingMessages, setPendingMessages] = useState<Message[]>([]);
  const [readBoundaries, setReadBoundaries] = useState({
    myReadCount: -1,
    otherReadCount: -1,
    initialCount: -1,
  });
  const [input, setInput] = useState("");
  const [warningDismissed, setWarningDismissed] = useState(
    () => sessionStorage.getItem("chat_warning_dismissed") === "true",
  );
  const messagesScrollRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const { subscribe, send, readyState } = useSocket();
  const navigate = useNavigate();
  const { addToast } = useToast();
  const [isDragOver, setIsDragOver] = useState(false);
  const dragCounter = useRef(0);

  const MIN_WIDTH = 220;
  const MAX_WIDTH = 480;
  const DEFAULT_WIDTH = 320;
  const [sidebarWidth, setSidebarWidth] = useState(DEFAULT_WIDTH);
  const [collapsed, setCollapsed] = useState(false);
  const [isDraggingState, setIsDraggingState] = useState(false);
  const isDragging = useRef(false);
  const dragStartX = useRef(0);
  const dragStartWidth = useRef(DEFAULT_WIDTH);

  const onMouseDown = useCallback(
    (e: React.MouseEvent) => {
      isDragging.current = true;
      setIsDraggingState(true);
      dragStartX.current = e.clientX;
      dragStartWidth.current = sidebarWidth;
      document.body.style.cursor = "col-resize";
      document.body.style.userSelect = "none";
    },
    [sidebarWidth],
  );

  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!isDragging.current) return;
      const delta = e.clientX - dragStartX.current;
      const next = Math.min(
        MAX_WIDTH,
        Math.max(MIN_WIDTH, dragStartWidth.current + delta),
      );
      if (dragStartWidth.current + delta < 30) {
        setCollapsed(true);
      } else {
        setCollapsed(false);
        setSidebarWidth(next);
      }
    };
    const onMouseUp = () => {
      if (isDragging.current) {
        isDragging.current = false;
        setIsDraggingState(false);
        document.body.style.cursor = "";
        document.body.style.userSelect = "";
      }
    };
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  const activeConvIdStr = searchParams.get("c");
  const activeConvId = activeConvIdStr
    ? parseInt(activeConvIdStr, 10)
    : conversations.length > 0
      ? conversations[0].id
      : null;
  const activeConv = conversations.find((c) => c.id === activeConvId);

  useEffect(() => {
    api.conversations().then(setConversations).catch(console.error);
  }, [readyState]);

  useEffect(() => {
    if (!activeConvIdStr && conversations.length > 0) {
      navigate(`?c=${conversations[0].id}`, { replace: true });
    }
  }, [activeConvIdStr, conversations, navigate]);

  useEffect(() => {
    let disposed = false;
    if (activeConvId) {
      api
        .messages(activeConvId)
        .then((data) => {
          if (disposed) return;
          setMessages(data);
          // Clear unread count when conversation is opened and messages are fetched
          setConversations((prev) => {
            const conv = prev.find((c) => c.id === activeConvId);
            if (conv) {
              const isBuyer = conv.buyer.id === user?.id;
              setReadBoundaries({
                myReadCount: isBuyer
                  ? conv.buyer_read_count
                  : conv.seller_read_count,
                otherReadCount: isBuyer
                  ? conv.seller_read_count
                  : conv.buyer_read_count,
                initialCount: data.length,
              });

              if (conv.unread_count > 0) {
                // Since we're zeroing it, we should update the global badge
                refreshBadges();
              }
            }
            return prev.map((c) =>
              c.id === activeConvId ? { ...c, unread_count: 0 } : c,
            );
          });
        })
        .catch(console.error);

      const refreshOffers = () => {
        Promise.all([api.conversations(), api.messages(activeConvId)])
          .then(([items, history]) => {
            if (disposed) return;
            setConversations(items);
            setMessages(history);
          })
          .catch(console.error);
      };
      // Another buyer's hold can expire without a socket event for this buyer.
      const refreshTimer =
        activeConv?.product.status === "reserved"
          ? setInterval(refreshOffers, 10000)
          : undefined;

      const unsubscribe = subscribe((data) => {
        if (
          data.type === "order_updated" ||
          data.type === "chat_offer_updated"
        ) {
          refreshOffers();
        }
        if (data.type === "chat_read_receipt") {
          setReadBoundaries((prev) => {
            if (data.conversation_id === activeConvId) {
              return { ...prev, otherReadCount: data.read_count };
            }
            return prev;
          });
        }

        if (data.type === "chat_message" && data.message) {
          if (
            data.conversation_id === activeConvId &&
            data.message.sender !== user?.id
          ) {
            // we are viewing this conversation, mark it as read immediately
            send({
              type: "mark_read",
              conversation_id: activeConvId,
            });
          }

          setMessages((prev) => {
            if (data.conversation_id !== activeConvId) return prev;
            if (prev.some((m) => m.id === data.message.id)) return prev;
            return [...prev, data.message];
          });
          if (data.message.sender === user?.id) {
            setPendingMessages((prev) => {
              const index = prev.findIndex((p) => p.type === data.message.type);
              if (index !== -1) {
                const next = [...prev];
                next.splice(index, 1);
                return next;
              }
              return prev;
            });
          }
          setConversations((prev) =>
            prev.map((c) =>
              c.id === data.conversation_id
                ? {
                    ...c,
                    last_message: data.message.text,
                    updated_at: data.message.created_at,
                    unread_count: (() => {
                      if (
                        c.id === activeConvId ||
                        data.message.sender === user?.id
                      ) {
                        return c.unread_count;
                      }
                      return c.unread_count + 1;
                    })(),
                  }
                : c,
            ),
          );
        }
      });

      return () => {
        disposed = true;
        clearInterval(refreshTimer);
        unsubscribe();
      };
    }
  }, [
    activeConvId,
    activeConv?.product.status,
    user?.id,
    refreshBadges,
    send,
    subscribe,
    readyState,
  ]);

  const lastMessageId = messages[messages.length - 1]?.id;
  useEffect(() => {
    const history = messagesScrollRef.current;
    history?.scrollTo({ top: history.scrollHeight, behavior: "smooth" });
  }, [activeConvId, lastMessageId]);

  const handleSend = () => {
    if (!input.trim() || !activeConvId) return;
    const text = input.trim();
    setPendingMessages((prev) => [
      ...prev,
      {
        id: Date.now(),
        sender: user!.id,
        type: "text",
        text,
        created_at: new Date().toISOString(),
      },
    ]);
    send({
      message: text,
      conversation_id: activeConvId,
      message_type: "text",
    });
    setInput("");
  };

  const uploadImageFile = async (file: File) => {
    if (!activeConvId || !user) return;

    if (!file.type.startsWith("image/")) {
      addToast({
        message: "Only image files are supported.",
        tone: "warn",
      });
      return;
    }

    const tempId = Date.now() + Math.random();
    const objectUrl = URL.createObjectURL(file);
    setPendingMessages((prev) => [
      ...prev,
      {
        id: tempId,
        sender: user.id,
        type: "image",
        text: objectUrl,
        created_at: new Date().toISOString(),
      },
    ]);

    try {
      const { url, key } = await api.getPresignedUrl(file.name, file.type);
      await fetch(url, {
        method: "PUT",
        headers: {
          "Content-Type": file.type,
        },
        body: file,
      });

      send({
        message: key,
        conversation_id: activeConvId,
        message_type: "image",
      });
    } catch (err) {
      console.error("Failed to upload image", err);
      setPendingMessages((prev) => prev.filter((p) => p.id !== tempId));
      addToast({
        message: "Failed to upload image. Please try again.",
        tone: "error",
      });
    }
  };

  const handleDragEnter = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!activeConvId) return;
    if (
      e.dataTransfer.types &&
      Array.from(e.dataTransfer.types).includes("Files")
    ) {
      dragCounter.current += 1;
      setIsDragOver(true);
    }
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!activeConvId) return;
    e.dataTransfer.dropEffect = "copy";
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current -= 1;
    if (dragCounter.current <= 0) {
      dragCounter.current = 0;
      setIsDragOver(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragCounter.current = 0;
    setIsDragOver(false);

    if (!activeConvId) return;

    const files = Array.from(e.dataTransfer.files);
    if (!files.length) return;

    let hasImage = false;
    files.forEach((file) => {
      if (file.type.startsWith("image/")) {
        hasImage = true;
        uploadImageFile(file);
      }
    });

    if (!hasImage) {
      addToast({
        message: "Only image files are supported.",
        tone: "warn",
      });
    }
  };

  const handlePaste = (e: React.ClipboardEvent) => {
    if (!e.clipboardData.files || e.clipboardData.files.length === 0) return;
    const files = Array.from(e.clipboardData.files);
    const imageFiles = files.filter((f) => f.type.startsWith("image/"));
    if (imageFiles.length > 0) {
      e.preventDefault();
      imageFiles.forEach(uploadImageFile);
    }
  };

  const getOtherUser = (conv: Conversation) => {
    return conv.buyer.id === user?.id ? conv.seller : conv.buyer;
  };

  return (
    <div className="absolute inset-0 flex w-full h-full overflow-hidden bg-surface">
      {/* Sidebar */}
      <div
        className={`relative flex flex-col bg-paper border-r border-line overflow-hidden shrink-0 ${isDraggingState ? "" : "transition-[width] duration-200 ease-out"}`}
        style={{ width: collapsed ? 0 : sidebarWidth }}
      >
        <div className="px-5 py-4 border-b border-line flex items-center justify-between">
          <h1 className="text-xl font-semibold tracking-tight text-ink">
            Messages
          </h1>
          <button
            onClick={() => setCollapsed(true)}
            className="p-2 rounded-lg text-ink-soft hover:text-ink hover:bg-surface transition-colors cursor-pointer"
            title="Collapse sidebar"
          >
            <PanelLeftClose className="size-4" />
          </button>
        </div>
        <div className="overflow-y-auto flex-1">
          {conversations.map((conv) => {
            const otherUser = getOtherUser(conv);
            const isBuyer = otherUser.id == conv.seller.id;
            return (
              <Link
                key={conv.id}
                to={`/messages?c=${conv.id}`}
                className={`flex gap-3 m-4 p-4 rounded-lg items-center transition-colors duration-200 hover:bg-surface ${
                  activeConvId === conv.id ? "bg-surface" : ""
                }`}
              >
                {conv.product.cover_url ? (
                  <ImageContainer
                    src={conv.product.cover_url}
                    className="w-14 h-14 rounded-lg"
                    alt={conv.product.title}
                  />
                ) : (
                  <Avatar
                    name={otherUser.display_name || otherUser.username}
                    size="lg"
                  />
                )}
                <div className="flex-1 min-w-0 w-full">
                  <div className="flex items-center gap-2">
                    <span className="font-medium text-ink truncate block">
                      {otherUser.display_name || otherUser.username}
                    </span>
                    <span
                      className={`truncate text-xs w-fit min-w-fit ${isBuyer ? "bg-brand-tint text-brand-dark" : "bg-paper text-ink-soft"} rounded-lg px-2 py-0.5`}
                    >
                      {isBuyer ? "seller" : "buyer"}
                    </span>
                    {conv.unread_count > 0 && (
                      <div className="flex h-5 w-5 min-w-5 items-center justify-center rounded-full bg-brand-deep text-[11px] font-bold text-white">
                        {conv.unread_count}
                      </div>
                    )}
                  </div>
                  <div className="text-xs text-ink-soft truncate mb-1">
                    {conv.product.title}
                  </div>
                  <div className="flex items-center justify-between">
                    <span
                      className={`text-sm truncate 
                      ${conv.unread_count ? "font-medium text-ink" : "text-ink-soft"}
                      ${!conv.last_message && "italic"}`}
                    >
                      {conv.last_message || "No messages yet"}
                    </span>
                    <span className="text-xs text-ink-faint shrink-0">
                      {formatTime(conv.updated_at)}
                    </span>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      </div>

      {/* Drag handle */}
      {!collapsed && (
        <div
          onMouseDown={onMouseDown}
          className="w-1 shrink-0 bg-line/50 cursor-col-resize hover:bg-brand/40 transition-colors duration-150 active:bg-brand/60"
        />
      )}

      {/* Collapse open button */}
      {collapsed && (
        <button
          onClick={() => setCollapsed(false)}
          className="shrink-0 flex items-center justify-center w-8 h-full bg-paper border-r border-line text-ink-soft hover:text-ink hover:bg-surface transition-colors cursor-pointer"
          title="Expand sidebar"
        >
          <PanelLeftOpen className="size-4" />
        </button>
      )}

      {/* Chat Area */}
      <div
        className="relative flex-1 min-h-0 min-w-0 overflow-hidden flex flex-col bg-surface"
        onDragEnter={handleDragEnter}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
      >
        {activeConv ? (
          <>
            {isDragOver && (
              <div className="absolute inset-0 z-50 flex flex-col items-center justify-center bg-surface/90 backdrop-blur-xs border-2 border-dashed border-brand m-3 rounded-2xl pointer-events-none transition-all">
                <UploadCloud className="size-12 text-brand animate-bounce" />
                <p className="mt-3 text-base font-semibold text-ink">
                  Drop image here to send
                </p>
                <p className="text-xs text-ink-soft">
                  Supports PNG, JPG, WebP, GIF
                </p>
              </div>
            )}
            {/* Chat Header */}
            <div className="flex shrink-0 items-center justify-between border-b border-line px-4 py-2">
              <Link
                to={`/users/${getOtherUser(activeConv).username}`}
                className="flex items-center gap-3 hover:bg-paper/50 px-4 py-2 rounded-xl transition-colors duration-200"
              >
                <Avatar
                  name={getOtherUser(activeConv).display_name}
                  size="md"
                />
                <div>
                  <div className="flex gap-3 items-center">
                    <span className="font-medium text-inkgap-3">
                      {getOtherUser(activeConv).display_name}
                    </span>
                    <span
                      className={`truncate text-xs w-fit min-w-fit ${getOtherUser(activeConv).id == activeConv.seller.id ? "bg-brand-tint text-brand-dark" : "bg-paper text-ink-soft"} rounded-lg px-2 py-0.5`}
                    >
                      {getOtherUser(activeConv).id == activeConv.seller.id
                        ? "seller"
                        : "buyer"}
                    </span>
                  </div>
                  <div className="text-xs text-ink-soft">
                    @{getOtherUser(activeConv).username}
                  </div>
                </div>
              </Link>
              <Link to={`/products/${activeConv.product.id}`}>
                <div className="flex items-center gap-3 hover:bg-paper/50 px-4 py-2 rounded-xl transition-colors duration-200">
                  {activeConv.product.cover_url && (
                    <ImageContainer
                      src={activeConv.product.cover_url}
                      className="w-10 h-10 rounded-lg"
                      alt={activeConv.product.title}
                    />
                  )}
                  <div>
                    <div className="font-medium text-ink">
                      {activeConv.product.title}
                    </div>
                    <div className="text-xs text-ink-soft">
                      {formatMoney(activeConv.product.price)}
                    </div>
                  </div>
                  <ChevronRight className="size-6 shrink-0" />
                </div>
              </Link>
            </div>

            {!warningDismissed && (
              <div className="bg-paper p-3 text-xs text-center border-b border-line text-ink-soft flex shrink-0 items-center justify-center gap-2">
                <ShieldAlert className="size-4 shrink-0" />
                Never pay outside UniMarket. Keep all communication on the
                platform.
                <button
                  onClick={() => {
                    sessionStorage.setItem("chat_warning_dismissed", "true");
                    setWarningDismissed(true);
                  }}
                  className="ml-auto p-1.5 rounded-lg hover:bg-surface hover:text-ink transition-colors cursor-pointer shrink-0"
                  title="Dismiss"
                >
                  <X className="size-4" />
                </button>
              </div>
            )}

            {/* Messages Area */}
            <div
              ref={messagesScrollRef}
              className="flex-1 min-h-0 min-w-0 overflow-y-auto overscroll-contain p-6 flex flex-col gap-4"
            >
              {messages.map((msg, index) => {
                const isMe = msg.sender === user?.id;
                const { myReadCount, otherReadCount, initialCount } =
                  readBoundaries;
                const isNewMessageBoundary =
                  index === myReadCount &&
                  myReadCount > 0 &&
                  myReadCount < initialCount;
                const isOtherLastRead = index === otherReadCount - 1 && isMe;

                return (
                  <div key={msg.id} className="flex shrink-0 flex-col">
                    {isNewMessageBoundary && (
                      <div className="flex items-center my-4 opacity-80">
                        <div className="flex-1 border-t border-brand/30"></div>
                        <span className="px-3 text-[11px] font-bold text-brand-dark uppercase tracking-wider">
                          New Messages
                        </span>
                        <div className="flex-1 border-t border-brand/30"></div>
                      </div>
                    )}
                    <div
                      className={`flex flex-col ${isMe ? "items-end" : "items-start"}`}
                    >
                      <div
                        className={
                          msg.offer
                            ? "max-w-full sm:max-w-[85%]"
                            : `max-w-[70%] wrap-break-word whitespace-pre-wrap rounded-2xl ${msg.type === "image" ? "overflow-hidden" : "px-4 py-2.5 text-sm"} ${
                                isMe
                                  ? msg.type === "image"
                                    ? "rounded-br-sm"
                                    : "bg-brand-deep text-white rounded-br-sm"
                                  : msg.type === "image"
                                    ? "rounded-bl-sm border border-line"
                                    : "bg-paper text-ink border border-line rounded-bl-sm"
                              }`
                        }
                      >
                        {msg.offer ? (
                          <ChatOfferCard
                            offer={msg.offer}
                            conversation={activeConv}
                            isBuyer={activeConv.buyer.id === user?.id}
                          />
                        ) : msg.type === "image" ? (
                          <ImageContainer
                            src={msg.text}
                            alt="Image message"
                            className="max-w-full h-auto"
                          />
                        ) : (
                          msg.text
                        )}
                      </div>
                      <div className="flex items-center gap-2 mt-1">
                        <span className="text-xs text-ink-faint">
                          {formatTime(msg.created_at)}
                        </span>
                        {isOtherLastRead && (
                          <span className="text-xs text-brand-dark font-medium">
                            Read
                          </span>
                        )}
                      </div>
                    </div>
                  </div>
                );
              })}
              {pendingMessages.map((msg) => (
                <div
                  key={msg.id}
                  className="flex shrink-0 flex-col items-end opacity-60"
                >
                  <div
                    className={`max-w-[70%] wrap-break-words whitespace-pre-wrap rounded-2xl ${msg.type === "image" ? "overflow-hidden" : "px-4 py-2.5 text-sm"} ${
                      msg.type === "image"
                        ? "rounded-br-sm"
                        : "bg-brand-deep text-white rounded-br-sm"
                    }`}
                  >
                    {msg.type === "image" ? (
                      <ImageContainer
                        src={msg.text}
                        alt="Image uploading"
                        className="max-w-full h-auto grayscale-30"
                      />
                    ) : (
                      msg.text
                    )}
                  </div>
                  <div className="flex items-center gap-2 mt-1">
                    <span className="text-xs text-ink-faint">Sending...</span>
                  </div>
                </div>
              ))}
            </div>

            <div className="relative shrink-0 p-4 bg-paper border-t border-line flex gap-2">
              <input
                type="file"
                accept="image/*"
                className="hidden"
                ref={fileInputRef}
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) {
                    uploadImageFile(file);
                  }
                  e.target.value = "";
                }}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="p-2 text-ink-soft hover:text-ink transition-colors cursor-pointer"
                title="Send image"
              >
                <ImageIcon className="size-5" />
              </button>
              {activeConv.seller.id === user?.id && (
                <OfferComposer key={activeConv.id} conversation={activeConv} />
              )}
              <input
                type="text"
                placeholder="Type a message..."
                className="flex-1 rounded-full border border-line bg-surface px-4 py-2 text-sm text-ink outline-none transition-colors focus:border-brand"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    handleSend();
                  }
                }}
                onPaste={handlePaste}
              />
              <Button
                disabled={!input.trim()}
                onClick={handleSend}
                className="rounded-full"
              >
                <Send className="size-4" />
              </Button>
            </div>
          </>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-ink-soft">
            <CircleAlert className="size-12 mb-4 text-ink-faint" />
            <p>
              {conversations.length === 0
                ? "You have no conversations yet."
                : "Select a conversation to start messaging"}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
