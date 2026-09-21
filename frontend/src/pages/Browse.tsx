import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { Alert } from '../components/Alert'
import { AppHeader } from '../components/AppHeader'
import { BackToTop } from '../components/BackToTop'
import { Button } from '../components/Button'
import { CategoryFilter } from '../components/CategoryFilter'
import { PriceRange } from '../components/PriceRange'
import { ProductCard } from '../components/ProductCard'
import { Select } from '../components/Select'
import { ApiError, api } from '../lib/api'
import { pageWindow } from '../lib/pagination'
import { useDocumentTitle } from '../lib/navigation'
import type { CatalogMeta, Category, Page, ProductSummary, User } from '../lib/api'

const PAGE_SIZE = 12
const FILTER_KEYS = ['q', 'category', 'condition', 'min_price', 'max_price'] as const
const CLEARABLE = ['q', 'condition', 'min_price', 'max_price'] as const

type Draft = Record<(typeof FILTER_KEYS)[number], string>

const EMPTY_DRAFT: Draft = {
  q: '',
  category: '',
  condition: '',
  min_price: '',
  max_price: '',
}

export function Browse() {
  const [params, setParams] = useSearchParams()
  const filterBar = useRef<HTMLDivElement>(null)

  const [user, setUser] = useState<User | null>(null)
  const [authLoaded, setAuthLoaded] = useState(false)
  const [categories, setCategories] = useState<Category[]>([])
  const [meta, setMeta] = useState<CatalogMeta | null>(null)

  const [result, setResult] = useState<{ key: string; page: Page<ProductSummary> } | null>(null)
  const [failure, setFailure] = useState<
    { key: string; message: string; status: number } | null
  >(null)
  const [resent, setResent] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  const applied = useMemo(() => {
    const next = { ...EMPTY_DRAFT }
    for (const key of FILTER_KEYS) next[key] = params.get(key) ?? ''
    return next
  }, [params])

  const key = params.toString()
  const seller = params.get('seller')
  const sort = params.get('sort') ?? 'new'

  useDocumentTitle(seller ? `Listings from @${seller}` : 'Browse')
  const current = Number(params.get('page') ?? '1')

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setAuthLoaded(true))
    api.categories().then(setCategories).catch(() => undefined)
    api.catalogMeta().then(setMeta).catch(() => undefined)
  }, [])

  useEffect(() => {
    const controller = new AbortController()

    api
      .products(Object.fromEntries(new URLSearchParams(key).entries()), controller.signal)
      .then((body) => setResult({ key, page: body }))
      .catch((error) => {
        if (controller.signal.aborted) return
        setFailure({
          key,
          message: error instanceof ApiError ? error.message : 'Could not load products.',
          status: error instanceof ApiError ? error.status : 0,
        })
      })

    return () => controller.abort()
  }, [key, attempt])

  const page = result?.key === key ? result.page : null
  const problem = failure?.key === key ? failure.message : null
  const badPage = failure?.key === key && failure.status === 404 && current > 1
  const loading = page === null && problem === null

  function commit(next: Partial<Draft & { sort: string; page: string; seller: string }>) {
    const merged = new URLSearchParams(params)
    for (const [key, value] of Object.entries(next)) {
      if (value) merged.set(key, value)
      else merged.delete(key)
    }
    if (!('page' in next)) merged.delete('page')
    setParams(merged, { replace: true })
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  function applyFilters(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const entries = new FormData(event.currentTarget)
    const next = { ...EMPTY_DRAFT }
    for (const field of FILTER_KEYS) next[field] = String(entries.get(field) ?? '').trim()
    commit(next)
  }

  function clearFilters() {
    setParams(new URLSearchParams(), { replace: true })
    window.scrollTo({ top: 0, behavior: 'auto' })
  }

  async function resendVerification() {
    if (!user) return
    try {
      const body = await api.resendVerification(user.email)
      setResent(body.detail)
    } catch (error) {
      setResent(error instanceof ApiError ? error.message : 'Could not resend right now.')
    }
  }

  const total = page?.count ?? 0
  const pages = Math.max(Math.ceil(total / (meta?.page_size ?? PAGE_SIZE)), 1)
  const from = total === 0 ? 0 : (current - 1) * (meta?.page_size ?? PAGE_SIZE) + 1
  const to = Math.min(current * (meta?.page_size ?? PAGE_SIZE), total)
  const filtered = CLEARABLE.some((key) => applied[key])

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={authLoaded} />

      <main className="mx-auto flex max-w-6xl flex-col gap-5 px-5 py-8 sm:px-8">
        {authLoaded && user === null && (
          <Alert tone="info">
            You are browsing as a visitor. Products and details are public, but saving,
            messaging and buying require a student account.
          </Alert>
        )}

        {authLoaded && user !== null && !user.is_email_verified && (
          <Alert tone="info">
            Your email is not verified yet, so you can browse but not list or buy.{' '}
            <button
              type="button"
              onClick={resendVerification}
              className="font-medium underline underline-offset-4"
            >
              Resend the verification link
            </button>
            .
          </Alert>
        )}

        {resent && <Alert tone="success">{resent}</Alert>}

        <div ref={filterBar}>
        <form
          key={`${key}|${categories.length}|${meta?.conditions.length ?? 0}|${meta?.price_ceiling ?? 0}`}
          onSubmit={applyFilters}
          className="rounded-2xl border border-line bg-surface p-3.5 sm:p-4"
        >
          <div className="mb-3">
            <CategoryFilter
              categories={categories}
              name="category"
              defaultValue={applied.category}
              onSelect={() => filterBar.current?.querySelector('form')?.requestSubmit()}
            />
          </div>

          <div className="grid gap-x-3 gap-y-2.5 sm:grid-cols-2 lg:grid-cols-[1.4fr_1fr_2.1fr_auto] lg:items-end">
            <Control label="Search keyword">
              <input
                type="search"
                name="q"
                defaultValue={applied.q}
                placeholder="e.g. calculator"
                className={inputClass}
              />
            </Control>

            <Control label="Condition">
              <Select
                name="condition"
                defaultValue={applied.condition}
                ariaLabel="Condition"
                options={[
                  { value: '', label: 'Any condition' },
                  ...(meta?.conditions ?? []),
                ]}
              />
            </Control>

            <div className="sm:col-span-2 lg:col-span-1">
              <Control label="Price range">
                <PriceRange
                  ceiling={meta?.price_ceiling ?? 200}
                  defaultMin={applied.min_price}
                  defaultMax={applied.max_price}
                />
              </Control>
            </div>

            <div className="flex items-end gap-2">
              <Button type="submit">Apply</Button>
              {filtered && (
                <Button type="button" variant="ghost" onClick={clearFilters}>
                  Clear
                </Button>
              )}
            </div>
          </div>
        </form>
        </div>

        {seller && (
          <div className="flex flex-wrap items-center gap-2 rounded-xl border border-line bg-surface px-3.5 py-2.5 text-sm">
            <span className="text-ink-soft">
              Listings from <b className="font-medium text-ink">@{seller}</b>
            </span>
            <button
              type="button"
              onClick={() => commit({ seller: '' })}
              className="ml-auto text-xs font-medium text-ink-soft underline decoration-line-strong
                underline-offset-4 transition-colors duration-200 hover:text-ink"
            >
              Show everyone
            </button>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-sm tabular-nums text-ink-soft" aria-live="polite">
            {loading ? 'Loading…' : `${total} ${total === 1 ? 'product' : 'products'}`}
          </p>
          <div className="flex items-center gap-2 text-sm text-ink-soft">
            <span id="sort-label">Sort</span>
            <Select
              className="w-48"
              value={sort}
              onChange={(next) => commit({ sort: next })}
              ariaLabel="Sort products"
              options={meta?.sorts ?? [{ value: 'new', label: 'Newest' }]}
            />
          </div>
        </div>

        {loading ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {Array.from({ length: meta?.page_size ?? PAGE_SIZE }).map((_, index) => (
              <div
                key={index}
                className="h-64 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </div>
        ) : problem ? (
          <div className="rounded-2xl border border-flag/30 bg-flag-tint px-6 py-14 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              {badPage ? 'That page does not exist' : 'Could not load products'}
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              {badPage
                ? 'The listings may have changed since this link was made.'
                : problem}
            </p>
            <Button
              onClick={() => {
                if (badPage) {
                  commit({ page: '' })
                  return
                }
                setFailure(null)
                setAttempt((count) => count + 1)
              }}
              className="mt-5"
            >
              {badPage ? 'Back to the first page' : 'Try again'}
            </Button>
          </div>
        ) : total === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              Nothing matches those filters
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              Try a broader price range, a different category, or clear the filters to see
              everything on UniMarket.
            </p>
            {filtered && (
              <Button variant="ghost" onClick={clearFilters} className="mt-5">
                Clear filters
              </Button>
            )}
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {page!.results.map((product, index) => (
              <ProductCard key={product.id} product={product} index={index} />
            ))}
          </div>
        )}

        {!loading && total > 0 && pages > 1 && (
          <nav className="flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4">
            <span className="text-sm tabular-nums text-ink-soft">
              Showing {from}–{to} of {total} products
            </span>
            <div className="flex items-center gap-1.5">
              <Button
                variant="ghost"
                disabled={current <= 1}
                onClick={() => commit({ page: String(current - 1) })}
              >
                ‹ Previous
              </Button>
              {pageWindow(current, pages).map((slot, index) =>
                slot === 'gap' ? (
                  <span
                    key={`gap-${index}`}
                    aria-hidden
                    className="px-1 text-sm text-ink-faint"
                  >
                    …
                  </span>
                ) : (
                  <button
                    key={slot}
                    type="button"
                    aria-current={slot === current ? 'page' : undefined}
                    aria-label={`Page ${slot}`}
                    onClick={() => commit({ page: String(slot) })}
                    className={`size-9 rounded-lg border text-sm tabular-nums transition-colors duration-200 ${
                      slot === current
                        ? 'border-brand bg-brand-tint font-medium text-brand-dark'
                        : 'border-line bg-surface text-ink-soft hover:border-line-strong hover:text-ink'
                    }`}
                  >
                    {slot}
                  </button>
                ),
              )}
              <Button
                variant="ghost"
                disabled={current >= pages}
                onClick={() => commit({ page: String(current + 1) })}
              >
                Next ›
              </Button>
            </div>
          </nav>
        )}
      </main>

      <BackToTop watch={filterBar} />
    </div>
  )
}

const inputClass =
  'w-full rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink outline-none ' +
  'transition-[border-color,box-shadow] duration-200 ease-soft ' +
  'hover:border-line-strong focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)]'

function Control({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs font-medium text-ink-soft">{label}</span>
      {children}
    </label>
  )
}
