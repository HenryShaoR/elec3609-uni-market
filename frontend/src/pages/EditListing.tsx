import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { AppHeader } from '../components/AppHeader'
import { Button } from '../components/Button'
import { api } from '../lib/api'
import type { User } from '../lib/api'
import { useDocumentTitle } from '../lib/navigation'

export function EditListing() {
  useDocumentTitle('Edit listing')

  const { id } = useParams()
  const [user, setUser] = useState<User | null>(null)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    api
      .me()
      .then((body) => setUser(body.user))
      .catch(() => setUser(null))
      .finally(() => setLoaded(true))
  }, [])

  return (
    <div className="min-h-dvh bg-paper">
      <AppHeader user={user} loaded={loaded} />
      <main className="mx-auto max-w-lg px-5 py-20 text-center sm:px-8">
        <h1 className="animate-rise text-2xl font-semibold tracking-tight text-ink">
          Editing is not built yet
        </h1>
        <p className="mt-3 animate-rise text-sm leading-relaxed text-ink-soft [animation-delay:0.06s]">
          The create and edit form is the next screen on the list. Status changes and deleting
          already work from the listing page.
        </p>
        <Link to={`/products/${id}`} className="mt-7 inline-block animate-rise [animation-delay:0.12s]">
          <Button>Back to the listing</Button>
        </Link>
      </main>
    </div>
  )
}
