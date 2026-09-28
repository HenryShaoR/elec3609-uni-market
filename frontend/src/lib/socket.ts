import { createContext, useContext } from "react";

export type SocketContextValue = {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  subscribe: (callback: (data: any) => void) => () => void;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  send: (data: any) => void;
  readyState: number;
};

export const SocketContext = createContext<SocketContextValue>({
  subscribe: () => () => {},
  send: () => {},
  readyState: 0, // WebSocket.CLOSED
});

export function useSocket() {
  return useContext(SocketContext);
}
