import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, Download, Loader2 } from 'lucide-react'
import { startRun } from '../lib/api'
import type { Market, RunsInfo } from '../lib/types'
import { useToast } from './Toast'
import { Button, Card } from './ui'

const NAME: Record<Market, string> = { stocks: 'US stocks and funds', crypto: 'Bitcoin, Ethereum and other coins' }

const NO_NETWORK = /no prices could be downloaded|Max retries|ProxyError|ConnectionError|ConnectTimeout|ReadTimeout|resolve/i

function state(r: RunsInfo, m: Market) {
  const p = r.progress?.[m]
  if (r.running[m]) {
    if (!p) return { text: 'Starting', part: 0 }
    return p.done < p.total ? { text: `${p.done} of ${p.total}`, part: p.done / p.total } : { text: 'Working out the results', part: 1 }
  }
  const last = r.runs.find((x) => x.market === m)
  if (last?.status === 'ok') return { text: 'Ready', part: 1, ok: true }
  return last?.status === 'failed' ? { text: 'Did not finish', part: 0, error: String(last.summary?.error ?? 'see Admin, Health') } : { text: 'Not started', part: 0 }
}

/** A new installation: nothing on this page means anything until the first prices are there, so say how far they are. */
export function FirstRunCard({ runs }: { runs: RunsInfo }) {
  const qc = useQueryClient()
  const toast = useToast()
  const todo = (['stocks', 'crypto'] as const).filter((m) => !runs.running[m] && !state(runs, m).ok)
  const go = useMutation({
    mutationFn: async () => { for (const m of todo) await startRun(m) },
    onError: (e) => toast(e.message, 'error'),
    onSettled: () => qc.invalidateQueries({ queryKey: ['runs'] }),
  })
  return (
    <Card className="p-4 sm:p-6">
      <section aria-label="First download" className="max-w-xl space-y-4">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold text-zinc-100">{runs.running.stocks || runs.running.crypto ? 'The app is getting its first prices' : 'The app needs its first prices'}</h2>
          <p className="text-sm text-zinc-300">
            The funds and coins of your portfolios come first, so the list of trades appears below within a minute or so. The rest takes several minutes, because it
            fetches years of history; after that it is a short update every day. You can close this page.
          </p>
        </div>
        <ul className="space-y-3">
          {(['stocks', 'crypto'] as const).map((m) => {
            const s = state(runs, m)
            return (
              <li key={m} className="space-y-1.5">
                <div className="flex items-center justify-between gap-3 text-sm">
                  <span className="text-zinc-100">{NAME[m]}</span>
                  <span className="num flex items-center gap-1.5 text-zinc-400">
                    {s.ok && <Check className="size-4 text-emerald-400" />}{runs.running[m] && <Loader2 className="size-3.5 animate-spin" />}{s.text}
                  </span>
                </div>
                <div role="progressbar" aria-label={NAME[m]} aria-valuenow={Math.round(s.part * 100)} aria-valuemin={0} aria-valuemax={100}
                  className="h-1.5 overflow-hidden rounded-full bg-zinc-800">
                  <div className="h-full rounded-full bg-accent transition-[width] duration-700" style={{ width: `${s.part * 100}%` }} />
                </div>
                {s.error && (
                  <div className="space-y-1 text-xs">
                    {NO_NETWORK.test(s.error) && <p className="text-rose-300">The price sources did not answer. Check that the computer the app runs on can reach the internet, then try again. It also tries by itself every hour.</p>}
                    <p className="break-words text-zinc-500">{s.error.slice(0, 160)}{s.error.length > 160 && '…'}</p>
                  </div>
                )}
              </li>
            )
          })}
        </ul>
        {todo.length > 0 && <Button size="sm" onClick={() => go.mutate()} disabled={go.isPending}><Download className="size-4" />Download prices</Button>}
      </section>
    </Card>
  )
}
