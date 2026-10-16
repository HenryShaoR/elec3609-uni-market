import { useEffect, useMemo, useRef, useState } from "react";
import { Link, Outlet, useNavigate } from "react-router-dom";
import {
  Bell,
  CreditCard,
  Gavel,
  Heart,
  LogOut,
  MessageCircleMore,
  MoreVertical,
  Plus,
  ReceiptText,
  ShieldCheck,
  UserCircle,
} from "lucide-react";
import { BadgeProvider } from "../components/BadgeProvider.tsx";
import { SocketProvider } from "../components/SocketProvider.tsx";
import { useBadges } from "../lib/badges.ts";
import { Button } from "../components/Button.tsx";
import { Logo } from "../components/Logo.tsx";
import { api } from "../lib/api.ts";
import type { User } from "../lib/api.ts";

export function Layout() {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true));
  }, []);

  async function signOut() {
    await api.logout().catch(() => undefined);
    navigate("/login", { replace: true });
  }

  return (
    <BadgeProvider active={user !== null}>
      <SocketProvider active={user !== null}>
        <div className="min-h-dvh bg-paper flex flex-col">
          <header className="sticky top-0 z-10 animate-settle border-b border-line backdrop-blur-md">
            <div className="mx-auto flex items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
              <Link
                to="/products"
                className="transition-opacity duration-200 hover:opacity-70"
              >
                <Logo className="text-base" />
              </Link>

              <div className="flex items-center gap-2.5 text-sm">
                {loaded &&
                  (user === null ? (
                    <Link to="/login">
                      <Button variant="ghost">Log in</Button>
                    </Link>
                  ) : (
                    <>
                      <Link to="/products/new" className="mr-1">
                        <Button>
                          <Plus className="w-4 h-4" />
                          <span className="hidden sm:block">List Item</span>
                        </Button>
                      </Link>
                      <UserDropdown user={user} signOut={signOut} />
                    </>
                  ))}
              </div>
            </div>
          </header>
          <div className="flex-1 relative">
            <Outlet context={{ user, loaded, setUser }} />
          </div>
        </div>
      </SocketProvider>
    </BadgeProvider>
  );
}

function UserDropdown({ user, signOut }: { user: User; signOut: () => void }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const { saved, unread, orders, messages } = useBadges();
  const total = useMemo(() => {
    return saved + unread + orders + messages;
  }, [saved, unread, orders, messages]);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [open]);

  return (
    <div ref={root} className="relative">
      <Button onClick={() => setOpen((o) => !o)} variant="ghost">
        <span className="max-w-32 truncate">
          {user.display_name || user.username}
        </span>
        <MoreVertical className="size-4" />
      </Button>
      {total > 0 && (
        <div className="absolute -right-1 -top-1 z-20 w-4 h-4 origin-top-right rounded-full border border-line bg-brand p-1" />
      )}

      {open && (
        <div className="absolute right-0 top-full z-20 mt-2 w-48 origin-top-right animate-pop rounded-xl border border-line bg-surface p-1 shadow-[0_18px_44px_-24px_rgb(0_0_0/0.45)] [animation-duration:0.18s]">
          {user.is_staff && (
            <>
              <Link
                to="/admin"
                onClick={() => setOpen(false)}
                className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper cursor-pointer hover:text-flag"
              >
                <ShieldCheck className="size-4" />
                <span>Administration</span>
              </Link>
              <div className="my-1 border-t border-line" />
            </>
          )}
          <Link
            to="/messages"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-blue-300 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <MessageCircleMore className="size-4" />
              <span>Messages</span>
            </div>
            {messages > 0 && (
              <span className="rounded-full bg-warn px-1.5 py-0.5 text-[10px] font-bold text-white">
                {messages > 99 ? "99+" : messages}
              </span>
            )}
          </Link>
          <Link
            to="/orders"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-warn cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <ReceiptText className="size-4" />
              <span>Orders</span>
            </div>
            {orders > 0 && (
              <span className="rounded-full bg-warn px-1.5 py-0.5 text-[10px] font-bold text-white">
                {orders > 99 ? "99+" : orders}
              </span>
            )}
          </Link>
          <Link
            to="/notifications"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-brand-dark cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <Bell className="size-4" />
              <span>Notifications</span>
            </div>
            {unread > 0 && (
              <span className="rounded-full bg-brand px-1.5 py-0.5 text-[10px] font-bold text-white">
                {unread > 99 ? "99+" : unread}
              </span>
            )}
          </Link>
          <Link
            to="/saved"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-flag cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <Heart className="size-4" />
              <span>Wishlist</span>
            </div>
            {saved > 0 && (
              <span className="rounded-full bg-flag px-1.5 py-0.5 text-[10px] font-bold text-white">
                {saved > 99 ? "99+" : saved}
              </span>
            )}
          </Link>
          <Link
            to="/peer-review"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-brand-dark cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <Gavel className="size-4" />
              <span>Community Review</span>
            </div>
          </Link>
          <div className="my-1 border-t border-line" />
          <Link
            to="/profile"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-blue-400 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <UserCircle className="size-4" />
              <span>Profile</span>
            </div>
          </Link>
          <Link
            to="/balance"
            onClick={() => setOpen(false)}
            className="flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-green-400 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <CreditCard className="size-4" />
              <span>${user.balance || "0.00"}</span>
            </div>
          </Link>
          <button
            onClick={() => {
              setOpen(false);
              signOut();
            }}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-sm text-ink-soft transition-colors hover:bg-paper hover:text-red-400 cursor-pointer"
          >
            <div className="flex items-center gap-2">
              <LogOut className="size-4" />
              <span>Sign out</span>
            </div>
          </button>
        </div>
      )}
    </div>
  );
}
