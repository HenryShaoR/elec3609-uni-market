import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  Send,
  Image as ImageIcon,
  CircleAlert,
  ShieldAlert,
} from "lucide-react";
import { Avatar } from "../components/Avatar";
import { Button } from "../components/Button";

// Mock data
const CONVERSATIONS = [
  {
    id: "conv_1",
    user: {
      username: "m.okafor",
      display_name: "Michael Okafor",
      avatar_url: null,
    },
    product: {
      id: "prod_1",
      title: "ThinkPad T14 Gen 2",
      price: 120000,
      image_url: null,
    },
    lastMessage: "Is this still available?",
    timestamp: "2023-10-25T10:00:00Z",
    unread: 1,
  },
  {
    id: "conv_2",
    user: {
      username: "l.zhang",
      display_name: "Lily Zhang",
      avatar_url: null,
    },
    product: {
      id: "prod_2",
      title: "Used iPad Pro 11-inch",
      price: 80000,
      image_url: null,
    },
    lastMessage: "Thanks! I'll pick it up tomorrow.",
    timestamp: "2023-10-24T15:30:00Z",
    unread: 0,
  },
];

interface Message {
  id: string;
  senderId: string;
  text: string;
  timestamp: string;
}

const MESSAGES: Record<string, Message[]> = {
  conv_1: [
    {
      id: "msg_1",
      senderId: "m.okafor",
      text: "Hi, is this ThinkPad still available?",
      timestamp: "2023-10-25T09:50:00Z",
    },
    {
      id: "msg_2",
      senderId: "me",
      text: "Yes it is! Are you interested?",
      timestamp: "2023-10-25T09:55:00Z",
    },
    {
      id: "msg_3",
      senderId: "m.okafor",
      text: "Is this still available?",
      timestamp: "2023-10-25T10:00:00Z",
    },
  ],
  conv_2: [
    {
      id: "msg_4",
      senderId: "me",
      text: "I can drop the price to $800.",
      timestamp: "2023-10-24T15:00:00Z",
    },
    {
      id: "msg_5",
      senderId: "l.zhang",
      text: "Deal.",
      timestamp: "2023-10-24T15:10:00Z",
    },
    {
      id: "msg_6",
      senderId: "l.zhang",
      text: "Thanks! I'll pick it up tomorrow.",
      timestamp: "2023-10-24T15:30:00Z",
    },
  ],
};

function formatTime(isoString: string) {
  const date = new Date(isoString);
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function Messages() {
  const [searchParams] = useSearchParams();
  const activeConvId = searchParams.get("c") || CONVERSATIONS[0].id;
  const activeConv = CONVERSATIONS.find((c) => c.id === activeConvId);
  const messages = activeConv ? MESSAGES[activeConv.id] : [];

  const [input, setInput] = useState("");

  return (
    <div className="absolute inset-0 flex w-full h-full overflow-hidden bg-surface">
      {/* Sidebar */}
      <div className="w-1/3 max-w-sm min-w-[280px] border-r border-line bg-paper flex flex-col">
        <div className="px-5 py-4 border-b border-line">
          <h1 className="text-xl font-semibold tracking-tight text-ink">
            Messages
          </h1>
        </div>
        <div className="overflow-y-auto flex-1">
          {CONVERSATIONS.map((conv) => (
            <Link
              key={conv.id}
              to={`/messages?c=${conv.id}`}
              className={`flex gap-3 p-4 transition-colors duration-200 border-b border-line hover:bg-surface ${
                activeConvId === conv.id ? "bg-surface" : ""
              }`}
            >
              <Avatar name={conv.user.display_name} size="lg" />
              <div className="flex-1 min-w-0">
                <div className="flex justify-between items-baseline mb-1">
                  <span className="font-medium text-ink truncate block">
                    {conv.user.display_name}
                  </span>
                  <span className="text-xs text-ink-faint shrink-0 ml-2">
                    {formatTime(conv.timestamp)}
                  </span>
                </div>
                <div className="text-xs text-ink-soft truncate mb-1">
                  {conv.product.title}
                </div>
                <div
                  className={`text-sm truncate ${conv.unread ? "font-medium text-ink" : "text-ink-soft"}`}
                >
                  {conv.lastMessage}
                </div>
              </div>
              {conv.unread > 0 && (
                <div className="self-center flex h-5 w-5 items-center justify-center rounded-full bg-brand text-[10px] font-bold text-white">
                  {conv.unread}
                </div>
              )}
            </Link>
          ))}
        </div>
      </div>

      {/* Chat Area */}
      <div className="flex-1 flex flex-col bg-surface">
        {activeConv ? (
          <>
            {/* Chat Header */}
            <div className="flex items-center justify-between border-b border-line px-6 py-4">
              <div className="flex items-center gap-3">
                <Avatar name={activeConv.user.display_name} size="md" />
                <div>
                  <div className="font-medium text-ink">
                    {activeConv.user.display_name}
                  </div>
                  <div className="text-xs text-ink-soft">
                    @{activeConv.user.username}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-3">
                <div className="text-sm border border-line rounded-lg px-3 py-1 bg-paper truncate max-w-[200px]">
                  {activeConv.product.title}
                </div>
                <Link to={`/products/${activeConv.product.id}`}>
                  <Button variant="ghost">View listing</Button>
                </Link>
              </div>
            </div>

            <div className="bg-paper p-3 text-xs text-center border-b border-line text-ink-soft flex items-center justify-center gap-2">
              <ShieldAlert className="size-4" />
              Never pay outside UniMarket. Keep all communication on the
              platform.
            </div>

            {/* Messages Area */}
            <div className="flex-1 overflow-y-auto p-6 flex flex-col gap-4">
              {messages.map((msg) => {
                const isMe = msg.senderId === "me";
                return (
                  <div
                    key={msg.id}
                    className={`flex flex-col ${isMe ? "items-end" : "items-start"}`}
                  >
                    <div
                      className={`max-w-[70%] rounded-2xl px-4 py-2.5 text-sm ${
                        isMe
                          ? "bg-brand text-white rounded-br-sm"
                          : "bg-paper text-ink border border-line rounded-bl-sm"
                      }`}
                    >
                      {msg.text}
                    </div>
                    <span className="text-[10px] text-ink-faint mt-1">
                      {formatTime(msg.timestamp)}
                    </span>
                  </div>
                );
              })}
            </div>

            {/* Input Area */}
            <div className="p-4 bg-paper border-t border-line flex gap-2">
              <button
                type="button"
                className="p-2 text-ink-soft hover:text-ink transition-colors"
                title="Send image (Coming later)"
              >
                <ImageIcon className="size-5" />
              </button>
              <input
                type="text"
                placeholder="Type a message..."
                className="flex-1 rounded-full border border-line bg-surface px-4 py-2 text-sm text-ink outline-none transition-colors focus:border-brand"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && input.trim()) {
                    // Mock send
                    setInput("");
                  }
                }}
              />
              <Button
                disabled={!input.trim()}
                onClick={() => {
                  if (input.trim()) {
                    setInput("");
                  }
                }}
                className="rounded-full"
              >
                <Send className="size-4 mr-2" />
                Send
              </Button>
            </div>
          </>
        ) : (
          <div className="flex-1 flex flex-col items-center justify-center text-ink-soft">
            <CircleAlert className="size-12 mb-4 text-ink-faint" />
            <p>Select a conversation to start messaging</p>
          </div>
        )}
      </div>
    </div>
  );
}
