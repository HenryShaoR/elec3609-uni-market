import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Alert } from '../components/Alert'
import { Button } from '../components/Button'
import { Logo } from '../components/Logo'
import { ApiError, api } from '../lib/api'
import type { User } from '../lib/api'

export function Products() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  const [user, setUser] = useState<User | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [resent, setResent] = useState<string | null>(null)

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true))
  }, [])

  async function signOut() {
    await api.logout().catch(() => undefined)
    navigate('/login', { replace: true })
  }

  async function resend() {
    if (!user) return
    try {
      const body = await api.resendVerification(user.email)
      setResent(body.detail)
    } catch (error) {
      setResent(error instanceof ApiError ? error.message : 'Could not resend right now.')
    }
  }

  const unverified = loaded && user !== null && !user.is_email_verified
  const guest = loaded && user === null

  return (
    <div className="min-h-dvh">
      <header className="animate-settle border-b border-line bg-surface">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-5 py-4">
          <Logo />
          <div className="flex items-center gap-3 text-sm">
            {guest && (
              <>
                <span className="text-ink-soft">Browsing as guest</span>
                <Link to="/login">
                  <Button variant="ghost">Log in</Button>
                </Link>
              </>
            )}
            {loaded && user && (
              <>
                <span className="text-ink-soft">{user.display_name || user.username}</span>
                <Button variant="ghost" onClick={signOut}>
                  Sign out
                </Button>
              </>
            )}
          </div>
        </div>
      </header>

      <main className="stagger mx-auto flex max-w-5xl flex-col gap-5 px-5 py-10">
        {(unverified || params.get('unverified') === '1') && user && (
          <Alert tone="info">
            Your email is not verified yet, so you can browse but not list or buy.{' '}
            <button
              type="button"
              onClick={resend}
              className="font-medium underline underline-offset-4"
            >
              Resend the verification link
            </button>
            .
          </Alert>
        )}

        {resent && <Alert tone="success">{resent}</Alert>}

        <div className="rounded-2xl border border-dashed border-line-strong bg-surface p-10 text-center">
          <h1 className="text-xl font-semibold tracking-tight text-ink">Product Browse</h1>
          <p className="mx-auto mt-2 max-w-md text-sm leading-relaxed text-ink-soft">
            Not built yet. Registration, email verification and login are done — this is where
            the marketplace lands next.
          </p>
        </div>
      </main>
    </div>
  )
}
