import { Link, useNavigate } from 'react-router-dom'
import { Button } from './Button'
import { Logo } from './Logo'
import { api } from '../lib/api'
import type { User } from '../lib/api'
import { useBadges } from '../lib/badges'

interface Props {
  user: User | null
  loaded: boolean
}

export function AppHeader({ user, loaded }: Props) {
  const navigate = useNavigate()
  const { saved, unread, orders, setSaved, setUnread, setOrders } = useBadges()

  async function signOut() {
    await api.logout().catch(() => undefined)
    setSaved(0)
    setUnread(0)
    setOrders(0)
    navigate('/login', { replace: true })
  }

  return (
    <header className="sticky top-0 z-10 animate-settle border-b border-line bg-paper">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5 sm:px-8">
        <Link to="/" className="transition-opacity duration-200 hover:opacity-70">
          <Logo className="text-base" />
        </Link>

        <div className="flex items-center gap-2 text-sm">
          {loaded && user === null && (
            <>
              <span className="hidden text-ink-soft sm:inline">Browsing as guest</span>
              <Link to="/login">
                <Button variant="ghost">Log in</Button>
              </Link>
            </>
          )}
          {loaded && user !== null && (
            <>
              <Link
                to="/profile"
                className="hidden max-w-36 truncate rounded-lg px-2 py-1 text-ink-soft
                  transition-colors duration-200 hover:bg-surface hover:text-ink sm:block"
              >
                {user.display_name || user.username}
              </Link>

              <IconLink
                to="/orders"
                label="Orders"
                count={orders}
                tone="bg-warn"
                hover="hover:text-warn"
              >
                <path d="M7 3h10v18l-2-1.4-1.5 1.4L12 19.6 10.5 21 9 19.6 7 21z" />
                <path d="M10 8.5h4" />
                <path d="M10 12.5h4" />
              </IconLink>

              <IconLink
                to="/notifications"
                label="Notifications"
                count={unread}
                tone="bg-brand"
                hover="hover:text-brand-dark"
              >
                <path d="M18 8.5a6 6 0 1 0-12 0c0 5-2 6.5-2 6.5h16s-2-1.5-2-6.5z" />
                <path d="M10.3 19a2 2 0 0 0 3.4 0" />
              </IconLink>

              <IconLink
                to="/saved"
                label="Wishlist"
                count={saved}
                tone="bg-flag"
                hover="hover:text-flag"
              >
                <path d="M12 20.5 4.2 12.9a4.6 4.6 0 0 1 6.5-6.5l1.3 1.2 1.3-1.2a4.6 4.6 0 0 1 6.5 6.5z" />
              </IconLink>

              <Button variant="ghost" onClick={signOut}>
                Sign out
              </Button>
            </>
          )}
        </div>
      </div>
    </header>
  )
}

function IconLink({
  to,
  label,
  count,
  tone,
  hover,
  children,
}: {
  to: string
  label: string
  count: number
  tone: string
  hover: string
  children: React.ReactNode
}) {
  return (
    <Link
      to={to}
      aria-label={`${label}, ${count} ${count === 1 ? 'item' : 'items'}`}
      className={`relative grid size-9 place-items-center rounded-full border border-line
        bg-surface text-ink-soft transition-[color,border-color,transform] duration-200
        ease-soft hover:-translate-y-0.5 hover:border-line-strong ${hover}`}
    >
      <svg
        viewBox="0 0 24 24"
        aria-hidden
        className="size-4.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        {children}
      </svg>
      {count > 0 && (
        <span
          aria-hidden
          className={`absolute -top-1 -right-1 grid min-w-4.5 animate-pop place-items-center
            rounded-full px-1 text-[10px] font-semibold text-white [animation-duration:0.3s] ${tone}`}
        >
          {count > 99 ? '99+' : count}
        </span>
      )}
    </Link>
  )
}
