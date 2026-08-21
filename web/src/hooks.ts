import { useCallback, useEffect, useRef, useState } from 'react'

export const POLL_INTERVAL_MS = 3000

/**
 * Poll a fetcher on an interval (default 3 s) so any ingest — PDF drop,
 * upload, email — reaches the UI within 5 s without a reload. State only
 * updates when the payload actually changed, so polling never causes
 * re-render churn.
 */
export function usePoll<T>(
  fetcher: () => Promise<T>,
  deps: unknown[],
  intervalMs: number = POLL_INTERVAL_MS,
): { data: T | null; error: string | null; loading: boolean; reload: () => void } {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const lastPayload = useRef<string>('')
  const generation = useRef(0)

  const tick = useCallback(async () => {
    const gen = generation.current
    try {
      const result = await fetcher()
      if (gen !== generation.current) return // deps changed mid-flight
      const payload = JSON.stringify(result)
      if (payload !== lastPayload.current) {
        lastPayload.current = payload
        setData(result)
      }
      setError(null)
    } catch (e) {
      if (gen !== generation.current) return
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      if (gen === generation.current) setLoading(false)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  useEffect(() => {
    generation.current += 1
    lastPayload.current = ''
    setLoading(true)
    void tick()
    const timer = setInterval(() => void tick(), intervalMs)
    return () => clearInterval(timer)
  }, [tick, intervalMs])

  return { data, error, loading, reload: () => void tick() }
}
