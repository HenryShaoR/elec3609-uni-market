import { useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { SocketContext } from "../lib/socket";
import { useBadges } from "../lib/badges";

const API_URL = import.meta.env.VITE_API_TARGET ?? window.location.origin;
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

    let disposed = false;
    let reconnectTimer: ReturnType<typeof setTimeout>;
    let retryDelay = 1000;

    function connect() {
      if (disposed) return;
      const socket = new WebSocket(`${WS_URL}/ws/notifications/`);
      ws.current = socket;

      socket.onopen = () => {
        retryDelay = 1000;
        setReadyState(socket.readyState);
      };
      socket.onclose = () => {
        if (disposed) return;
        setReadyState(socket.readyState);
        reconnectTimer = setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 2, 30000);
      };

      socket.onmessage = (event) => {
        const data = JSON.parse(event.data);
        const isMessagesPage = window.location.pathname.startsWith("/messages");
        const match = window.location.search.match(/[?&]c=(\d+)/);
        const urlConvId = match ? parseInt(match[1], 10) : null;

        if (
          (data.type === "chat_message" &&
            (!isMessagesPage || urlConvId !== data.conversation_id)) ||
          data.type === "chat_read_receipt" ||
          data.type === "badge_update" ||
          data.type === "order_updated"
        ) {
          refresh();
        }
        listeners.current.forEach((c) => c(data));
      };
    }
    connect();

    return () => {
      disposed = true;
      clearTimeout(reconnectTimer);
      ws.current?.close();
      ws.current = null;
    };
  }, [active, refresh]);

  return (
    <SocketContext.Provider value={{ subscribe, send, readyState }}>
      {children}
    </SocketContext.Provider>
  );
}
