import { useCallback, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { api } from '../lib/api'
import { SavedCountContext } from '../lib/savedCount'

export function SavedCountProvider({ children }: { children: ReactNode }) {
  const [count, setCount] = useState(0)

  const refresh = useCallback(() => {
    api
      .savedCount()
      .then((body) => setCount(body.count))
      .catch(() => setCount(0))
  }, [])

  useEffect(() => {
    refresh()
  }, [refresh])

  return (
    <SavedCountContext.Provider value={{ count, refresh, setCount }}>
      {children}
    </SavedCountContext.Provider>
  )
}
