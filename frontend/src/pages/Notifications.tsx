import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Alert } from '../components/Alert'
import { AppHeader } from '../components/AppHeader'
import { BackLink } from '../components/BackLink'
import { Button } from '../components/Button'
import { ApiError, api } from '../lib/api'
import type { Notification, User } from '../lib/api'
import { useBadges } from '../lib/badges'
import { loginPath, useDocumentTitle } from '../lib/navigation'

function since(iso: string) {
  const seconds = Math.floor((Date.now() - new Date(iso).getTime()) / 1000)
  const units: [number, Intl.RelativeTimeFormatUnit][] = [
    [60, 'second'],
    [3600, 'minute'],
    [86400, 'hour'],
    [604800, 'day'],
  ]
  const formatter = new Intl.RelativeTimeFormat('en-AU', { numeric: 'auto' })
  if (seconds < 60) return formatter.format(-seconds, 'second')
  for (let index = 1; index < units.length; index += 1) {
    if (seconds < units[index][0]) {
      return formatter.format(-Math.floor(seconds / units[index - 1][0]), units[index][1])
    }
  }
  return formatter.format(-Math.floor(seconds / 604800), 'week')
}

export function Notifications() {
  const navigate = useNavigate()
  const { setUnread } = useBadges()

  const [user, setUser] = useState<User | null>(null)
  const [authLoaded, setAuthLoaded] = useState(false)

  useDocumentTitle('Notifications')
  const [rows, setRows] = useState<Notification[] | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  useEffect(() => {
    api
      .me()
      .then((body) => {
        setUser(body.user)
        if (body.user === null)
          navigate(loginPath(window.location.pathname), { replace: true })
      })
      .catch(() => setUser(null))
      .finally(() => setAuthLoaded(true))
  }, [navigate])

  useEffect(() => {
    api
      .notifications()
      .then((body) => {
        setRows(body)
        if (body.some((row) => !row.is_read)) {
          api.markNotificationsRead().catch(() => undefined)
          setUnread(0)
        }
      })
      .catch((error) => {
        setRows([])
        if (error instanceof ApiError && error.status !== 403) setProblem(error.message)
      })
  }, [setUnread])

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={authLoaded} />

      <main className="mx-auto flex max-w-3xl flex-col gap-5 px-5 py-8 sm:px-8">
        <BackLink fallback="/products" />

        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Notifications</h1>
          {rows !== null && rows.length > 0 && (
            <span className="text-sm tabular-nums text-ink-soft">{rows.length}</span>
          )}
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {rows === null ? (
          <div className="flex flex-col gap-2">
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                key={index}
                className="h-20 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">Nothing yet</h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              You will hear from us when something on your wishlist gets reserved or sold.
            </p>
            <Link to="/products" className="mt-5 inline-block">
              <Button>Browse listings</Button>
            </Link>
          </div>
        ) : (
          <ul className="stagger flex flex-col gap-2">
            {rows.map((row) => (
              <li key={row.id}>
                <Link
                  to={row.product_id ? `/products/${row.product_id}` : '/products'}
                  className={`flex items-start gap-3 rounded-2xl border bg-surface p-4
                    transition-[border-color,transform] duration-200 ease-soft
                    hover:-translate-y-0.5 hover:border-line-strong ${
                      row.is_read ? 'border-line' : 'border-brand/40'
                    }`}
                >
                  <span
                    aria-hidden
                    className={`mt-1.5 size-2 shrink-0 rounded-full ${
                      row.is_read ? 'bg-line-strong' : 'bg-brand'
                    }`}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium tracking-tight text-ink">
                      {row.title}
                    </span>
                    {row.body && (
                      <span className="mt-0.5 block text-xs leading-relaxed text-ink-soft">
                        {row.body}
                      </span>
                    )}
                  </span>
                  <span className="shrink-0 text-xs whitespace-nowrap text-ink-faint">
                    {since(row.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}

        <Alert tone="pending">
          Only wishlist updates are wired up so far. Messages from buyers and transaction
          updates will appear here once those parts are built.
        </Alert>
      </main>
    </div>
  )
}
