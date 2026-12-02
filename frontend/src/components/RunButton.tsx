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
      toast(`Rulare pornită: ${market === 'stocks' ? 'acțiuni' : 'crypto'}`)
      qc.invalidateQueries({ queryKey: ['runs'] })
    },
    onError: (e) => toast(e instanceof ApiError && e.status === 409 ? 'O rulare este deja în curs' : `Eroare: ${e.message}`, 'error'),
  })
  const go = (market: Market) => { setOpen(false); m.mutate(market) }
  return (
    <div className="relative">
      <Button onClick={() => setOpen((o) => !o)} disabled={m.isPending} aria-label="Rulează acum">
        {busy ? <Loader2 className="size-4 animate-spin" /> : <Play className="size-4" />}
        <span className="hidden sm:inline">{busy ? 'Rulează…' : 'Rulează acum'}</span>
        <ChevronDown className="size-3.5" />
      </Button>
      {open && (
        <div className="absolute right-0 z-20 mt-1 w-44 overflow-hidden rounded-lg border border-zinc-800 bg-zinc-900 shadow-xl">
          {(['stocks', 'crypto'] as Market[]).map((mk) => (
            <button key={mk} disabled={running?.[mk]} onClick={() => go(mk)}
              className="block w-full px-3 py-2 text-left text-sm text-zinc-200 hover:bg-zinc-800 disabled:opacity-40">
              {mk === 'stocks' ? 'Acțiuni SUA' : 'Crypto'}{running?.[mk] ? ' (în curs)' : ''}
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
