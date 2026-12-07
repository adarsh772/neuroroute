import { useEffect, useState } from 'react'

export function useElapsed(active: boolean): number {
  const [startedAt, setStartedAt] = useState<number | null>(null)
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    if (!active) {
      setStartedAt(null)
      setElapsed(0)
      return
    }
    const start = Date.now()
    setStartedAt(start)
    setElapsed(0)
    const interval = window.setInterval(() => {
      setElapsed((Date.now() - start) / 1000)
    }, 250)
    return () => window.clearInterval(interval)
  }, [active])

  useEffect(() => {
    if (startedAt === null) {
      return
    }
    setElapsed((Date.now() - startedAt) / 1000)
  }, [startedAt])

  return elapsed
}
