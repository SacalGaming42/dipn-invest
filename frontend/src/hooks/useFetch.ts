import { useCallback, useEffect, useRef, useState } from 'react'
import { extractApiError } from '../services/errors'

type Status = 'idle' | 'loading' | 'success' | 'error'

interface State<T> {
  data: T | null
  error: string | null
  status: Status
}

/**
 * Minimal "fetch-on-mount + retry" hook.
 *
 * Use for one-shot reads where SWR/react-query would be overkill.
 * Returns `{ data, error, status, reload }`. `status` lets the caller
 * pick a skeleton/empty/error UI without juggling 3 booleans.
 */
export function useFetch<T>(fetcher: () => Promise<T>, deps: unknown[] = []) {
  const [state, setState] = useState<State<T>>({
    data: null,
    error: null,
    status: 'idle',
  })

  // Track the latest call so an in-flight request from a prior render
  // doesn't clobber a fresh result.
  const seq = useRef(0)
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  const run = useCallback(() => {
    const my = ++seq.current
    setState((s) => ({ ...s, status: 'loading', error: null }))
    fetcherRef
      .current()
      .then((data) => {
        if (my === seq.current) {
          setState({ data, error: null, status: 'success' })
        }
      })
      .catch((err) => {
        if (my === seq.current) {
          setState((s) => ({ ...s, error: extractApiError(err), status: 'error' }))
        }
      })
  }, [])

  useEffect(() => {
    run()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)

  return { ...state, reload: run }
}
