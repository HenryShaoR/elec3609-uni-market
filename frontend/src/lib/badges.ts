import { createContext, useContext } from "react";

export interface BadgeValue {
  saved: number;
  unread: number;
  orders: number;
  refresh: () => void;
  setSaved: (value: number) => void;
  setUnread: (value: number) => void;
  setOrders: (value: number) => void;
}

export const BadgeContext = createContext<BadgeValue>({
  saved: 0,
  unread: 0,
  orders: 0,
  refresh: () => {},
  setSaved: () => {},
  setUnread: () => {},
  setOrders: () => {},
});

export function useBadges() {
  return useContext(BadgeContext);
}
