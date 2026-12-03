import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, Loader2, Play } from 'lucide-react'
import { ApiError, startRun } from '../lib/api'
import type { Market } from '../lib/types'
import { useToast } from './Toast'
import { Button } from './ui'

export function RunButton({ running }: { running: Record<Market, boolean> | undefined }) {
  const [open, setOpen] = useState(false)
  const toast = useToast()
  const qc = useQueryClient()
  const busy = running ? running.stocks || running.crypto : false
  const m = useMutation({
    mutationFn: (market: Market) => startRun(market),
    onSuccess: (_, market) => {
      toast(`Run started: ${market === 'stocks' ? 'stocks' : 'crypto'}`)
      qc.invalidateQueries({ queryKey: ['runs'] })
    },
    onError: (e) => toast(e instanceof ApiError && e.status === 409 ? 'A run is already in progress' : `Error: ${e.message}`, 'error'),
  })
  const go = (market: Market) => { setOpen(false); m.mutate(market) }
  const label = running?.stocks && running?.crypto ? 'Running stocks & crypto…' : running?.stocks ? 'Running stocks…' : 'Running crypto…'
  return (
    <div className="relative">
      <Button variant="secondary" size="sm" onClick={() => setOpen((o) => !o)} disabled={m.isPending}
        aria-label={busy ? label : 'Run now'} aria-haspopup="menu" aria-expanded={open}
        className={busy ? 'border-emerald-500/40 text-emerald-200' : undefined}>
        {busy ? <Loader2 className="size-4 animate-spin text-emerald-400" /> : <Play className="size-4" />}
        <span className="hidden sm:inline">{busy ? label : 'Run now'}</span>
        <span className="sm:hidden">{busy ? 'Running' : 'Run'}</span>
        <ChevronDown className="size-3.5 opacity-70" />
      </Button>
      {open && (
        <div role="menu" className="absolute right-0 z-30 mt-1.5 w-48 overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900/95 p-1 shadow-2xl backdrop-blur">
          {(['stocks', 'crypto'] as Market[]).map((mk) => (
            <Button key={mk} role="menuitem" variant="ghost" size="sm" disabled={running?.[mk]} onClick={() => go(mk)}
              className="w-full justify-start">
              <Play className="size-3.5" />{mk === 'stocks' ? 'Run US stocks' : 'Run crypto'}{running?.[mk] ? ' (running)' : ''}
            </Button>
          ))}
        </div>
      )}
    </div>
  )
}
