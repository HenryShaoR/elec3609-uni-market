import { useEffect } from "react";

export function loginPath(returnTo: string) {
  return `/login?next=${encodeURIComponent(returnTo)}`;
}

export function safeNext(value: string | null) {
  if (!value) return null;
  if (!value.startsWith("/") || value.startsWith("//")) return null;
  return value;
}

export function useDocumentTitle(title: string | null) {
  useEffect(() => {
    if (!title) return;
    const previous = document.title;
    document.title = `${title} · UniMarket`;
    return () => {
      document.title = previous;
    };
  }, [title]);
}
