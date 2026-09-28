import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../lib/api";
import { BadgeContext } from "../lib/badges";

export function BadgeProvider({
  active,
  children,
}: {
  active: boolean;
  children: ReactNode;
}) {
  const [saved, setSaved] = useState(0);
  const [unread, setUnread] = useState(0);
  const [orders, setOrders] = useState(0);
  const [messages, setMessages] = useState(0);

  const refresh = useCallback(() => {
    if (!active) return;
    api
      .savedCount()
      .then((body) => setSaved(body.count))
      .catch(() => setSaved(0));
    api
      .unreadCount()
      .then((body) => setUnread(body.count))
      .catch(() => setUnread(0));
    api
      .openOrderCount()
      .then((body) => setOrders(body.count))
      .catch(() => setOrders(0));
    api
      .unreadMessagesCount()
      .then((body) => setMessages(body.count))
      .catch(() => setMessages(0));
  }, [active]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <BadgeContext.Provider
      value={{
        saved,
        unread,
        orders,
        messages,
        refresh,
        setSaved,
        setUnread,
        setOrders,
        setMessages,
      }}
    >
      {children}
    </BadgeContext.Provider>
  );
}
