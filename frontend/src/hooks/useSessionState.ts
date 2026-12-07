import { useEffect, useState } from 'react'

export function useSessionState<T>(
  key: string,
  initialValue: T,
): [T, (value: T | ((current: T) => T)) => void] {
  const [value, setValue] = useState<T>(() => {
    try {
      const stored = window.sessionStorage.getItem(key)
      if (stored) {
        return JSON.parse(stored) as T
      }
    } catch {
      // Ignore malformed or unavailable session storage.
    }
    return initialValue
  })

  useEffect(() => {
    try {
      window.sessionStorage.setItem(key, JSON.stringify(value))
    } catch {
      // Session storage can be unavailable in private or embedded contexts.
    }
  }, [key, value])

  return [value, setValue]
}
