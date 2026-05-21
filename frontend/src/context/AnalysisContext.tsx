import { createContext, useContext, useState, useCallback, useEffect, useRef } from 'react'
import { getLatestAnalysis } from '../api'
import type { AnalysisRun } from '../types'

interface RunningAnalysis {
  runId: number
  ticker: string
  startedAt: number  // Date.now()
  run: AnalysisRun | null
}

interface AnalysisContextType {
  running: Record<string, RunningAnalysis>
  startTracking: (ticker: string, runId: number) => void
  stopTracking: (ticker: string) => void
  getRunning: (ticker: string) => RunningAnalysis | undefined
}

const AnalysisContext = createContext<AnalysisContextType>({
  running: {},
  startTracking: () => {},
  stopTracking: () => {},
  getRunning: () => undefined,
})

const STORAGE_KEY = 'stock-analyzer-running'

function loadPersistedRunning(): Record<string, RunningAnalysis> {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw) as Record<string, RunningAnalysis>
    // Filter out stale entries (older than 30 min)
    const now = Date.now()
    const filtered: Record<string, RunningAnalysis> = {}
    for (const [k, v] of Object.entries(parsed)) {
      if (now - v.startedAt < 30 * 60 * 1000) {
        filtered[k] = { ...v, run: null } // don't persist stale run data
      }
    }
    return filtered
  } catch {
    return {}
  }
}

function persistRunning(running: Record<string, RunningAnalysis>) {
  try {
    // Only persist ticker/runId/startedAt, not the full run object
    const slim: Record<string, { runId: number; ticker: string; startedAt: number }> = {}
    for (const [k, v] of Object.entries(running)) {
      slim[k] = { runId: v.runId, ticker: v.ticker, startedAt: v.startedAt }
    }
    localStorage.setItem(STORAGE_KEY, JSON.stringify(slim))
  } catch { /* ignore */ }
}

export function AnalysisProvider({ children }: { children: React.ReactNode }) {
  const [running, setRunning] = useState<Record<string, RunningAnalysis>>(loadPersistedRunning)
  const intervalsRef = useRef<Record<string, ReturnType<typeof setInterval>>>({})
  const mountedRef = useRef(false)

  // Persist running state whenever it changes (skip initial mount to avoid re-serializing immediately)
  useEffect(() => {
    if (mountedRef.current) {
      persistRunning(running)
    }
  }, [running])

  const stopTracking = useCallback((ticker: string) => {
    if (intervalsRef.current[ticker]) {
      clearInterval(intervalsRef.current[ticker])
      delete intervalsRef.current[ticker]
    }
    setRunning((prev) => {
      const next = { ...prev }
      delete next[ticker]
      return next
    })
  }, [])

  const startPolling = useCallback((ticker: string) => {
    // Clear any existing interval for this ticker
    if (intervalsRef.current[ticker]) {
      clearInterval(intervalsRef.current[ticker])
    }

    const poll = async () => {
      try {
        const data = await getLatestAnalysis(ticker)
        setRunning((prev) => {
          if (!prev[ticker]) return prev
          return { ...prev, [ticker]: { ...prev[ticker], run: data } }
        })
        if (data.status !== 'running' && data.status !== 'pending') {
          if (intervalsRef.current[ticker]) {
            clearInterval(intervalsRef.current[ticker])
            delete intervalsRef.current[ticker]
          }
          // Keep in running map for 5s so user can see final state, then remove
          setTimeout(() => {
            setRunning((prev) => {
              const next = { ...prev }
              delete next[ticker]
              return next
            })
          }, 5000)
        }
      } catch { /* ignore */ }
    }

    // Initial poll
    setTimeout(poll, 500)
    intervalsRef.current[ticker] = setInterval(poll, 3000)
  }, [])

  const startTracking = useCallback((ticker: string, runId: number) => {
    setRunning((prev) => ({
      ...prev,
      [ticker]: { runId, ticker, startedAt: Date.now(), run: null },
    }))
    startPolling(ticker)
  }, [startPolling])

  // On mount, resume polling for persisted running analyses (use state already loaded by useState init)
  useEffect(() => {
    mountedRef.current = true
    setRunning((current) => {
      const tickers = Object.keys(current)
      if (tickers.length > 0) {
        tickers.forEach((ticker) => startPolling(ticker))
      }
      return current
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const getRunning = useCallback(
    (ticker: string) => running[ticker],
    [running],
  )

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      Object.values(intervalsRef.current).forEach(clearInterval)
    }
  }, [])

  return (
    <AnalysisContext.Provider value={{ running, startTracking, stopTracking, getRunning }}>
      {children}
    </AnalysisContext.Provider>
  )
}

export function useAnalysisTracker() {
  return useContext(AnalysisContext)
}
