import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Alert } from '../components/Alert'
import { AppHeader } from '../components/AppHeader'
import { BackLink } from '../components/BackLink'
import { api } from '../lib/api'
import { loginPath, useDocumentTitle } from '../lib/navigation'
import type { User } from '../lib/api'

export function Profile() {
  const navigate = useNavigate()
  const [user, setUser] = useState<User | null>(null)
  const [loaded, setLoaded] = useState(false)

  useDocumentTitle('Your profile')

  useEffect(() => {
    api
      .me()
      .then((body) => {
        setUser(body.user)
        if (body.user === null)
          navigate(loginPath(window.location.pathname), { replace: true })
      })
      .catch(() => setUser(null))
      .finally(() => setLoaded(true))
  }, [navigate])

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={loaded} />

      <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
        <BackLink />
        <h1 className="text-2xl font-semibold tracking-tight text-ink">Your profile</h1>

        {user && (
          <dl className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface text-sm">
            <Row label="Display name">{user.display_name || '—'}</Row>
            <Row label="Username">@{user.username}</Row>
            <Row label="Educational email">
              <span className="flex items-center gap-2">
                {user.email}
                {user.is_email_verified && (
                  <span className="rounded-md bg-brand-tint px-1.5 py-0.5 text-[11px] font-semibold text-brand-dark">
                    Verified
                  </span>
                )}
              </span>
            </Row>
            <Row label="Can trade">{user.can_trade ? 'Yes' : 'Not until verified'}</Row>
          </dl>
        )}

        <Alert tone="pending">
          Editing your details, your listings, transaction history and ratings will live here.
        </Alert>
      </main>
    </div>
  )
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-3">
      <dt className="shrink-0 text-ink-soft">{label}</dt>
      <dd className="text-right font-medium text-ink">{children}</dd>
    </div>
  )
}
