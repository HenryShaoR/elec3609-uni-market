import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Alert } from '../components/Alert'
import { AppHeader } from '../components/AppHeader'
import { Button } from '../components/Button'
import { CategoryChip } from '../components/CategoryChip'
import { ApiError, api } from '../lib/api'
import type { SavedEntry, User } from '../lib/api'
import {
  CONDITION_LABELS,
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  formatMoney,
} from '../lib/product'
import { useSavedCount } from '../lib/savedCount'

export function Saved() {
  const navigate = useNavigate()
  const { setCount, refresh } = useSavedCount()

  const [user, setUser] = useState<User | null>(null)
  const [authLoaded, setAuthLoaded] = useState(false)
  const [entries, setEntries] = useState<SavedEntry[] | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [removing, setRemoving] = useState<number | null>(null)

  useEffect(() => {
    api
      .me()
      .then((body) => {
        setUser(body.user)
        if (body.user === null) navigate('/login', { replace: true })
      })
      .catch(() => setUser(null))
      .finally(() => setAuthLoaded(true))
  }, [navigate])

  useEffect(() => {
    api
      .saved()
      .then((rows) => {
        setEntries(rows)
        setCount(rows.length)
      })
      .catch((error) => {
        setEntries([])
        if (error instanceof ApiError && error.status !== 403) setProblem(error.message)
      })
  }, [setCount])

  async function remove(productId: number) {
    setRemoving(productId)
    try {
      await api.unsaveProduct(productId)
      setEntries((rows) => {
        const next = (rows ?? []).filter((row) => row.product.id !== productId)
        setCount(next.length)
        return next
      })
    } catch (error) {
      setProblem(error instanceof ApiError ? error.message : 'Could not remove that item.')
      refresh()
    } finally {
      setRemoving(null)
    }
  }

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={authLoaded} />

      <main className="mx-auto flex max-w-4xl flex-col gap-5 px-5 py-8 sm:px-8">
        <button
          type="button"
          onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/products'))}
          className="-ml-1 inline-flex w-fit items-center gap-1.5 rounded-lg px-1 py-0.5 text-sm
            text-ink-soft transition-colors duration-200 hover:text-ink"
        >
          <svg
            viewBox="0 0 24 24"
            aria-hidden
            className="size-4"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d="M19 12H5M11 18l-6-6 6-6" />
          </svg>
          Back
        </button>

        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">Wishlist</h1>
          {entries !== null && (
            <span className="text-sm tabular-nums text-ink-soft">
              {entries.length} {entries.length === 1 ? 'item' : 'items'}
            </span>
          )}
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {entries === null ? (
          <div className="flex flex-col gap-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                key={index}
                className="h-28 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </div>
        ) : entries.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              Nothing saved yet
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              Tap the heart on any listing to keep it here. Saved items show their live status,
              so you will see when one gets reserved or sold.
            </p>
            <Link to="/products" className="mt-5 inline-block">
              <Button>Browse listings</Button>
            </Link>
          </div>
        ) : (
          <ul className="stagger flex flex-col gap-3">
            {entries.map((entry) => {
              const product = entry.product
              return (
                <li
                  key={entry.id}
                  className="flex flex-wrap items-center gap-4 rounded-2xl border border-line
                    bg-surface p-3 transition-[border-color,box-shadow] duration-300 ease-soft
                    hover:border-line-strong"
                >
                  <Link
                    to={`/products/${product.id}`}
                    className="aspect-[4/3] w-24 shrink-0 overflow-hidden rounded-xl
                      bg-linear-to-br from-line/70 to-paper"
                  >
                    {product.cover && (
                      <img src={product.cover} alt="" className="size-full object-cover" />
                    )}
                  </Link>

                  <div className="min-w-[10rem] flex-1">
                    <Link
                      to={`/products/${product.id}`}
                      className="text-sm font-medium tracking-tight text-ink
                        transition-colors duration-200 hover:text-brand-dark"
                    >
                      {product.title}
                    </Link>
                    <p className="mt-0.5 text-base font-semibold tabular-nums text-ink">
                      {formatMoney(product.price, true)}
                    </p>
                    <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-soft">
                      <CategoryChip slug={product.category.slug} name={product.category.name} />
                      <span>{CONDITION_LABELS[product.condition] ?? product.condition}</span>
                      <span className="text-ink-faint">
                        · {product.seller.display_name || product.seller.username}
                      </span>
                    </div>
                  </div>

                  <span
                    className={`shrink-0 ${STATUS_BADGE} ${STATUS_STYLES[product.status] ?? ''}`}
                  >
                    {STATUS_LABELS[product.status] ?? product.status}
                  </span>

                  <div className="flex shrink-0 gap-2">
                    <Link to={`/products/${product.id}`}>
                      <Button variant="ghost">View</Button>
                    </Link>
                    <Button
                      variant="danger"
                      loading={removing === product.id}
                      onClick={() => remove(product.id)}
                    >
                      Remove
                    </Button>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </main>
    </div>
  )
}
