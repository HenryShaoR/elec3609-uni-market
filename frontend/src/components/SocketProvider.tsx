import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { SocketContext } from "../lib/socket";
import { useBadges } from "../lib/badges";

const API_URL = import.meta.env.VITE_API_TARGET ?? "http://localhost:8000";
const WS_URL = API_URL.replace(/^http/, "ws");

export function SocketProvider({
  children,
  active,
}: {
  children: ReactNode;
  active: boolean;
}) {
  const { refresh } = useBadges();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const listeners = useRef<((data: any) => void)[]>([]);
  const ws = useRef<WebSocket | null>(null);
  const [readyState, setReadyState] = useState(0);

  const subscribe = useCallback(
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    (callback: (data: any) => void) => {
      listeners.current.push(callback);
      return () => {
        listeners.current = listeners.current.filter((c) => c !== callback);
      };
    },
    [],
  );

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const send = useCallback((data: any) => {
    if (ws.current?.readyState === WebSocket.OPEN) {
      ws.current.send(JSON.stringify(data));
    }
  }, []);

  useEffect(() => {
    if (!active) return;

    const socket = new WebSocket(`${WS_URL}/ws/notifications/`);
    ws.current = socket;

    socket.onopen = () => setReadyState(socket.readyState);
    socket.onclose = () => setReadyState(socket.readyState);

    socket.onmessage = (event) => {
      const data = JSON.parse(event.data);
      const isMessagesPage = window.location.pathname.startsWith("/messages");
      const match = window.location.search.match(/[?&]c=(\d+)/);
      const urlConvId = match ? parseInt(match[1], 10) : null;

      if (
        (data.type === "chat_message" &&
          (!isMessagesPage || urlConvId !== data.conversation_id)) ||
        data.type === "chat_read_receipt" ||
        data.type === "badge_update"
      ) {
        refresh();
      }
      listeners.current.forEach((c) => c(data));
    };

    return () => {
      socket.close();
      ws.current = null;
    };
  }, [active, refresh]);

  return (
    <SocketContext.Provider
      value={{ subscribe, send, readyState }}
    >
      {children}
    </SocketContext.Provider>
  );
}
