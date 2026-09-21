import { useCallback, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../lib/api'
import { BadgeContext } from '../lib/badges'

export function BadgeProvider({ children }: { children: ReactNode }) {
  const [saved, setSaved] = useState(0)
  const [unread, setUnread] = useState(0)

  const refresh = useCallback(() => {
    api
      .savedCount()
      .then((body) => setSaved(body.count))
      .catch(() => setSaved(0))
    api
      .unreadCount()
      .then((body) => setUnread(body.count))
      .catch(() => setUnread(0))
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  return (
    <BadgeContext.Provider value={{ saved, unread, refresh, setSaved, setUnread }}>
      {children}
    </BadgeContext.Provider>
  )
}
