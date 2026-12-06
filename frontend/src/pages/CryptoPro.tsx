import { useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getProBrain, getProTrades } from '../lib/api'
import { fmtPrice } from '../lib/format'
import { Badge, Card, CardHeader, EmptyState, Skeleton } from '../components/ui'

const signed = (x: number | null | undefined) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x).toFixed(2)}`)
const when = (ms: number) => new Date(ms).toLocaleString('en-US', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })

function SavedTrades() {
  const q = useQuery({ queryKey: ['pro-trades'], queryFn: getProTrades, refetchInterval: 15_000 })
  if (q.isError) return <Card><EmptyState title="Could not load the saved trades">{(q.error as Error).message}</EmptyState></Card>
  if (!q.data) return <Skeleton className="h-64" />
  const { trades, stats } = q.data
  return (
    <Card>
      <CardHeader title="Saved trades (Crypto Pro database)"
        sub={stats.n ? `${stats.n} trades · ${Math.round((stats.win_rate ?? 0) * 100)}% wins · P&L ${signed(stats.total_pnl)} · worst run ${signed(stats.max_drawdown)}`
          : 'Every simulated trade the Crypto Pro app closes is stored here permanently, even if the browser is cleared.'} />
      {!trades.length ? <EmptyState title="No trades yet">Open the app tab and let it run; closed trades appear here.</EmptyState> : (
        <div className="overflow-x-auto">
          <table aria-label="Crypto Pro trades" className="w-full min-w-[760px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className="px-3 py-2 font-medium">Closed</th><th className="px-3 py-2 font-medium">Symbol</th>
              <th className="px-3 py-2 font-medium">Side</th><th className="px-3 py-2 font-medium">Entry → exit</th>
              <th className="px-3 py-2 font-medium">Reason</th><th className="px-3 py-2 text-right font-medium">P&L</th>
              <th className="px-3 py-2 text-right font-medium">On margin</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/70">
              {trades.map((t) => (
                <tr key={`${t.id}-${t.exit_time}`}>
                  <td className="px-3 py-2 text-zinc-400">{when(t.exit_time)}</td>
                  <td className="px-3 py-2 font-semibold text-zinc-100">{t.symbol}<span className="ml-1 text-xs font-normal text-zinc-500">{t.interval} · {t.leverage}x{t.manual ? ' · manual' : ''}</span></td>
                  <td className="px-3 py-2">{t.direction > 0 ? <Badge tone="green">Long</Badge> : <Badge tone="violet">Short</Badge>}</td>
                  <td className="num px-3 py-2 text-zinc-300">{fmtPrice(t.entry_price)} → {fmtPrice(t.exit_price)}</td>
                  <td className="px-3 py-2 text-zinc-400">{t.reason}</td>
                  <td className={clsx('num px-3 py-2 text-right', t.trade_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{signed(t.trade_pnl)}</td>
                  <td className={clsx('num px-3 py-2 text-right', t.pnl_pct >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{signed(t.pnl_pct)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

/** A separate app with its own engine and database: nothing here reads or changes the main signals, positions or
 *  settings. The app itself runs unchanged in a frame held by the app shell (so it keeps running on other pages);
 *  its saves are archived on the server. */
function BrainStatus() {
  const q = useQuery({ queryKey: ['pro-brain'], queryFn: getProBrain, refetchInterval: 15_000 })
  if (!q.data) return null
  const b = q.data
  const i = (b.info ?? {}) as { coin?: string; tf?: string; leverage?: number; autoTrade?: boolean }
  return b.alive ? (
    <p className="inline-flex items-center gap-2 text-xs text-emerald-300">
      <span className="size-2 rounded-full bg-emerald-400 animate-pulse-dot text-emerald-400" />
      {`Always-on brain: running · ${i.coin ?? '?'} ${i.tf ?? ''} · ${i.leverage ?? '?'}× · auto-trade ${i.autoTrade ? 'on' : 'off'} · last heartbeat ${Math.round(b.seconds_ago ?? 0)}s ago`}
    </p>
  ) : (
    <p className="text-xs text-amber-300">Always-on brain: not running — Crypto Pro trades only while this page is open. Start the crypto-pro-brain service in Dockge to keep it on 24/7.</p>
  )
}

export default function CryptoPro() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('tab') === 'trades' ? 'trades' : 'app'
  const setTab = (v: 'app' | 'trades') => setParams(v === 'app' ? {} : { tab: v })
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-zinc-50">Crypto Pro</h1>
          <p className="text-sm text-zinc-400">A separate short-term crypto simulator with its own database. Paper trades only.</p>
          <BrainStatus />
        </div>
        <div role="tablist" aria-label="Crypto Pro" className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
          {([['app', 'App'], ['trades', 'Saved trades']] as const).map(([v, label]) => (
            <button key={v} role="tab" type="button" aria-selected={tab === v} onClick={() => setTab(v)}
              className={clsx('rounded-md px-3 py-1.5 text-xs font-medium transition', tab === v ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-zinc-200')}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {tab === 'trades' && <SavedTrades />}
    </div>
  )
}
