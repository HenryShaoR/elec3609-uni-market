import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '../components/Button'
import { Icon } from '../components/Icon'
import { Logo } from '../components/Logo'
import { api } from '../lib/api'
import type { User } from '../lib/api'

const STEPS = [
  {
    icon: 'tag' as const,
    title: 'List what you are done with',
    body: 'A photo, a price, a condition. Textbooks, desks, kettles, the bike you rode twice.',
  },
  {
    icon: 'chat' as const,
    title: 'Agree with the buyer',
    body: 'Message them, settle on a price, then meet on campus or arrange delivery.',
  },
  {
    icon: 'cycle' as const,
    title: 'Pass it on',
    body: 'Mark it sold, rate each other, and it starts the next year with someone else.',
  },
]

const REASONS = [
  {
    title: 'Verified students only',
    body: 'Every account is tied to a university address ending in edu.au, confirmed by email before anyone can list or buy.',
  },
  {
    title: 'No middleman',
    body: 'You keep what you sell. UniMarket handles the listing, the messages and the record — not your money.',
  },
  {
    title: 'Built for campus',
    body: 'Hand it over between lectures, or arrange delivery if it will not fit on a bus. Your call, every time.',
  },
]

const CATEGORIES = [
  'Textbooks',
  'Desks & chairs',
  'Electronics',
  'Bikes',
  'Kitchen',
  'Lab kit',
  'Sports',
  'Room decor',
]

export function Landing() {
  const [user, setUser] = useState<User | null>(null)

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
  }, [])

  return (
    <div className="min-h-dvh bg-paper">
      <header className="sticky top-0 z-10 animate-settle border-b border-line/70 bg-paper/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-4 sm:px-8">
          <Logo className="text-base" />
          <nav className="flex items-center gap-2">
            {user ? (
              <Link to="/products">
                <Button>
                  Continue as {user.display_name || user.username}
                  <Icon name="arrow" className="size-4" />
                </Button>
              </Link>
            ) : (
              <>
                <Link to="/register" className="hidden sm:block">
                  <Button variant="ghost">Create an account</Button>
                </Link>
                <Link to="/login">
                  <Button>Log in</Button>
                </Link>
              </>
            )}
          </nav>
        </div>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div
            aria-hidden
            className="pointer-events-none absolute -top-40 left-1/2 size-[36rem] -translate-x-1/2
              animate-pop rounded-full bg-brand/12 blur-3xl [animation-duration:1.4s]"
          />
          <div className="relative mx-auto grid max-w-6xl gap-12 px-5 py-16 sm:px-8 lg:grid-cols-[1fr_1fr] lg:items-center lg:py-24">
            <div className="stagger">
              <span className="inline-flex items-center gap-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium text-ink-soft">
                <Icon name="shield" className="size-3.5 text-brand" />
                Students only · verified edu.au
              </span>

              <h1 className="mt-5 text-4xl leading-[1.05] font-semibold tracking-tight text-ink sm:text-5xl lg:text-6xl">
                Pass it on to the
                <br />
                next student.
              </h1>

              <p className="mt-5 max-w-lg text-base leading-relaxed text-ink-soft">
                UniMarket is the second-hand marketplace for your campus. Textbooks, desks, bikes,
                kettles — whatever got you through the year, someone else needs next.
              </p>

              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link to="/login">
                  <Button className="px-5 py-3">
                    Log in
                    <Icon name="arrow" className="size-4" />
                  </Button>
                </Link>
                <Link to="/register">
                  <Button variant="ghost" className="px-5 py-3">
                    Create an account
                  </Button>
                </Link>
              </div>

              <p className="mt-4 text-xs text-ink-faint">
                Browsing is open to everyone. Listing and buying need a verified student account.
              </p>
            </div>

            <HeroCards />
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8">
          <h2 className="text-sm font-semibold tracking-wide text-ink-faint uppercase">
            How it works
          </h2>
          <div className="mt-7 grid gap-4 sm:grid-cols-3">
            {STEPS.map((step, index) => (
              <article
                key={step.title}
                className="group rounded-2xl border border-line bg-surface p-6
                  transition-[transform,border-color,box-shadow] duration-300 ease-soft
                  hover:-translate-y-1 hover:border-line-strong
                  hover:shadow-[0_18px_40px_-28px_rgb(0_0_0/0.45)]"
              >
                <div className="flex items-center justify-between">
                  <span className="grid size-10 place-items-center rounded-xl bg-brand-tint text-brand-dark transition-transform duration-300 ease-soft group-hover:scale-105">
                    <Icon name={step.icon} />
                  </span>
                  <span className="text-xs tabular-nums text-ink-faint">0{index + 1}</span>
                </div>
                <h3 className="mt-4 font-semibold tracking-tight text-ink">{step.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-soft">{step.body}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="bg-ink py-16 text-paper">
          <div className="mx-auto max-w-6xl px-5 sm:px-8">
            <h2 className="max-w-xl text-2xl leading-tight font-semibold tracking-tight sm:text-3xl">
              A marketplace that already knows you go here.
            </h2>
            <div className="mt-10 grid gap-8 sm:grid-cols-3">
              {REASONS.map((reason) => (
                <div key={reason.title}>
                  <span aria-hidden className="block h-px w-10 bg-brand" />
                  <h3 className="mt-4 font-semibold tracking-tight">{reason.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-paper/65">{reason.body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-5 py-16 sm:px-8">
          <h2 className="text-sm font-semibold tracking-wide text-ink-faint uppercase">
            What moves on UniMarket
          </h2>
          <ul className="mt-6 flex flex-wrap gap-2.5">
            {CATEGORIES.map((category) => (
              <li
                key={category}
                className="rounded-full border border-line bg-surface px-4 py-2 text-sm text-ink-soft
                  transition-[color,border-color,transform] duration-200 ease-soft
                  hover:-translate-y-px hover:border-brand hover:text-ink"
              >
                {category}
              </li>
            ))}
          </ul>
        </section>

        <section className="mx-auto max-w-6xl px-5 pb-20 sm:px-8">
          <div className="relative overflow-hidden rounded-[28px] border border-line bg-surface px-6 py-14 text-center sm:px-12">
            <div
              aria-hidden
              className="pointer-events-none absolute -bottom-32 left-1/2 size-96 -translate-x-1/2 rounded-full bg-brand/12 blur-3xl"
            />
            <div className="relative">
              <h2 className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl">
                Something is gathering dust right now.
              </h2>
              <p className="mx-auto mt-3 max-w-md text-sm leading-relaxed text-ink-soft">
                Sign in with your university email and put it back in circulation.
              </p>
              <div className="mt-7 flex flex-wrap justify-center gap-3">
                <Link to="/login">
                  <Button className="px-5 py-3">
                    Log in
                    <Icon name="arrow" className="size-4" />
                  </Button>
                </Link>
                <Link to="/register">
                  <Button variant="ghost" className="px-5 py-3">
                    Create an account
                  </Button>
                </Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-3 px-5 py-8 text-xs text-ink-faint sm:flex-row sm:px-8">
          <Logo className="text-sm text-ink-soft" />
          <p>ELEC3609 · Internet Software Platforms</p>
        </div>
      </footer>
    </div>
  )
}

function HeroCards() {
  return (
    <div className="hidden grid-cols-2 gap-4 lg:grid" aria-hidden>
      <div className="flex flex-col gap-4">
        <Card title="Organic Chemistry, 9th" meta="Like new · $45" tone="available" delay="0.18s" />
        <Card title="Kettle, 1.7L" meta="Good · $15" tone="available" delay="0.30s" />
      </div>
      <div className="flex translate-y-10 flex-col gap-4">
        <Card title="Desk lamp" meta="Good · $12" tone="reserved" delay="0.24s" />
        <Card title="Road bike, 54cm" meta="Fair · $180" tone="sold" delay="0.36s" />
      </div>
    </div>
  )
}

const tones = {
  available: { label: 'Available', className: 'border-brand text-brand-dark' },
  reserved: { label: 'Reserved', className: 'border-dashed border-ink-faint text-ink-soft' },
  sold: { label: 'Sold', className: 'border-ink-faint bg-ink-faint/15 text-ink-soft' },
}

function Card({
  title,
  meta,
  tone,
  delay,
}: {
  title: string
  meta: string
  tone: keyof typeof tones
  delay: string
}) {
  const badge = tones[tone]
  return (
    <article
      style={{ animationDelay: delay }}
      className="animate-rise rounded-2xl border border-line bg-surface p-3
        shadow-[0_18px_44px_-34px_rgb(0_0_0/0.5)]
        transition-[transform,box-shadow] duration-300 ease-soft
        hover:-translate-y-1 hover:shadow-[0_26px_56px_-34px_rgb(0_0_0/0.55)]"
    >
      <div className="aspect-[4/3] rounded-xl bg-linear-to-br from-line/70 to-paper" />
      <div className="mt-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium tracking-tight text-ink">{title}</p>
          <p className="mt-0.5 text-xs text-ink-soft">{meta}</p>
        </div>
        <span
          className={`shrink-0 rounded-md border px-1.5 py-0.5 text-[10px] font-semibold ${badge.className}`}
        >
          {badge.label}
        </span>
      </div>
    </article>
  )
}
