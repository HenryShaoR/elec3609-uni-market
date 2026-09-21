import { createContext, useContext } from 'react'

export interface SavedCountValue {
  count: number
  refresh: () => void
  setCount: (value: number) => void
}

export const SavedCountContext = createContext<SavedCountValue>({
  count: 0,
  refresh: () => {},
  setCount: () => {},
})

export function useSavedCount() {
  return useContext(SavedCountContext)
}
