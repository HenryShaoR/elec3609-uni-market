import { createContext, useContext, useState, useCallback } from "react";
import type { ReactNode } from "react";
import { Toast } from "../components/Toast";
import type { Tone } from "../components/Toast";

interface ToastMessage {
  id: number;
  message: string;
  tone?: Tone;
  actionLabel?: string;
  actionTo?: string;
  duration?: number;
}

interface ToastContextType {
  addToast: (toast: Omit<ToastMessage, "id">) => void;
}

const ToastContext = createContext<ToastContextType | null>(null);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<ToastMessage | null>(null);

  const addToast = useCallback((t: Omit<ToastMessage, "id">) => {
    setToast({ ...t, id: Date.now() });
  }, []);

  return (
    <ToastContext.Provider value={{ addToast }}>
      {children}
      {toast && (
        <Toast
          key={toast.id}
          message={toast.message}
          tone={toast.tone}
          actionLabel={toast.actionLabel}
          actionTo={toast.actionTo}
          duration={toast.duration}
          onClose={() => setToast(null)}
        />
      )}
    </ToastContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useToast() {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error("useToast must be used within a ToastProvider");
  }
  return context;
}
