import { useEffect, useRef, useState } from 'react'
import { useQueryClient, type Query } from '@tanstack/react-query'
import type { Run } from '../lib/types'
import { Button } from './ui'

const FORMS = ['admin-settings', 'settings', 'runs', 'health']      // a refresh would wipe what you are typing there
const RETRY_MS = 20_000
const broken = (q: Query) => q.state.status === 'error' && q.isActive()

/** Keeps an open page honest. A finished run changes signals, trades and SELL alerts, so everything on screen is read again;
 *  and when something could not be read, a banner says so (old numbers and empty lists look just like good ones). */
export function Freshness({ runs }: { runs: Run[] | undefined }) {
  const qc = useQueryClient()
  const finished = runs && Math.max(0, ...runs.filter((r) => r.finished_at).map((r) => r.id))
  const seen = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (finished === undefined) return
    if (seen.current !== undefined && finished > seen.current) qc.invalidateQueries({ predicate: (q) => !FORMS.includes(String(q.queryKey[0])) })
    seen.current = finished
  }, [finished, qc])

  const [failed, setFailed] = useState(false)
  useEffect(() => {
    const look = () => setFailed(qc.getQueryCache().getAll().some(broken))
    look()
    return qc.getQueryCache().subscribe(() => queueMicrotask(look))
  }, [qc])
  const again = () => qc.refetchQueries({ predicate: broken })
  useEffect(() => {
    if (!failed) return
    const t = setInterval(() => qc.refetchQueries({ predicate: broken }), RETRY_MS)
    return () => clearInterval(t)
  }, [failed, qc])

  if (!failed) return null
  return (
    <div role="alert" className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 bg-rose-500/15 px-4 py-1.5 text-center text-sm text-rose-300">
      <span>Part of this page could not be loaded. What you see may be old or incomplete.</span>
      <Button size="sm" variant="ghost" onClick={again}>Try again</Button>
    </div>
  )
}
