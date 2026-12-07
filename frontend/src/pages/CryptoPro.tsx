import { Link, useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { getProBrain, getProBreakdown, getProEnabled, getProTrades } from '../lib/api'
import type { ProBreakdown, ProGroupRow } from '../lib/types'
import { fmtPrice } from '../lib/format'
import { Badge, Card, CardHeader, EmptyState, Skeleton, Stat } from '../components/ui'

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

const pct = (x: number | null | undefined) => (x == null ? '—' : `${Math.round(x * 100)}%`)
const usd = (x: number | null | undefined) => (x == null ? '—' : `${x < 0 ? '−' : ''}$${Math.abs(x).toFixed(2)}`)
const tone = (x: number | null | undefined) => (x == null || x === 0 ? undefined : x > 0 ? 'green' as const : 'red' as const)

/** The honest question first: is the win rate above the one this payoff needs? */
function Verdict({ s, need }: { s: ProBreakdown['summary']; need: number }) {
  if (s.n < need) return <p className="text-sm text-zinc-300">{`Too few trades to judge yet: ${s.n} of ${need}. Results before that are mostly luck.`}</p>
  if (s.win_rate == null || s.breakeven_win_rate == null)
    return <p className="text-sm text-zinc-300">{s.total_pnl >= 0 ? 'No losing trades yet — keep watching.' : 'No winning trades yet.'}</p>
  const above = s.win_rate > s.breakeven_win_rate
  return (
    <p className={clsx('text-sm font-medium', above ? 'text-emerald-300' : 'text-rose-300')}>
      {above ? `Above break-even: ${pct(s.win_rate)} wins vs ${pct(s.breakeven_win_rate)} needed with this payoff (average win ${usd(s.avg_win)}, average loss ${usd(s.avg_loss)}).`
        : `Losing money: ${pct(s.win_rate)} wins, but this payoff needs ${pct(s.breakeven_win_rate)} to break even (average win ${usd(s.avg_win)}, average loss ${usd(s.avg_loss)}).`}
    </p>
  )
}

const GROUPS: [keyof ProBreakdown['groups'], string, string?][] = [
  ['coin', 'By coin'], ['side', 'By side'], ['hour', 'By time of day', 'Entry time, Bucharest'], ['reason', 'By exit reason'],
  ['confidence', 'By signal confidence'], ['regime', 'By market regime', 'Main app regime when the trade opened'],
  ['mode', 'By how it opened'],
]

function GroupTable({ title, note, rows }: { title: string; note?: string; rows: ProGroupRow[] }) {
  return (
    <Card>
      <CardHeader title={title} sub={note} />
      {!rows.length ? <p className="p-4 text-sm text-zinc-500">No trades.</p> : (
        <div className="overflow-x-auto px-2 pb-2">
          <table aria-label={title} className="w-full text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className="px-2 py-1.5 font-medium" /><th className="px-2 py-1.5 text-right font-medium">Trades</th>
              <th className="px-2 py-1.5 text-right font-medium">Wins</th><th className="px-2 py-1.5 text-right font-medium">Avg trade</th>
              <th className="px-2 py-1.5 text-right font-medium">Avg R</th><th className="px-2 py-1.5 text-right font-medium">Total</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/70">
              {rows.map((r) => (
                <tr key={r.key} className={clsx(r.small && 'text-zinc-500')}>
                  <td className="px-2 py-1.5 font-medium text-zinc-200">{r.key}{r.small && <span className="ml-1.5 text-xs font-normal text-zinc-500">few trades</span>}</td>
                  <td className="num px-2 py-1.5 text-right">{r.n}</td>
                  <td className="num px-2 py-1.5 text-right">{pct(r.win_rate)}</td>
                  <td className={clsx('num px-2 py-1.5 text-right', !r.small && (r.avg_pnl ?? 0) < 0 && 'text-rose-300', !r.small && (r.avg_pnl ?? 0) > 0 && 'text-emerald-300')}>{usd(r.avg_pnl)}</td>
                  <td className="num px-2 py-1.5 text-right">{r.avg_r == null ? '—' : `${r.avg_r >= 0 ? '+' : '−'}${Math.abs(r.avg_r).toFixed(2)}R`}</td>
                  <td className="num px-2 py-1.5 text-right">{usd(r.total_pnl)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

/** What works and what doesn't, from every trade in the Crypto Pro database. */
function ProStatsTab() {
  const q = useQuery({ queryKey: ['pro-breakdown'], queryFn: getProBreakdown, refetchInterval: 30_000 })
  if (q.isError) return <Card><EmptyState title="Could not load the stats">{(q.error as Error).message}</EmptyState></Card>
  if (!q.data) return <Skeleton className="h-64" />
  const { summary: s, groups, small_sample: need } = q.data
  if (!s.n) return <Card><EmptyState title="No closed trades yet">The stats fill in as Crypto Pro closes trades.</EmptyState></Card>
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Is it making money?" sub="Every closed trade in the Crypto Pro database, fees included." />
        <div className="p-4">
        <Verdict s={s} need={need} />
        <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Stat label="Trades" value={s.n} />
          <Stat label="Win rate" value={pct(s.win_rate)} hint={`needed: ${pct(s.breakeven_win_rate)}`} />
          <Stat label="Average trade" value={usd(s.expectancy)} tone={tone(s.expectancy)} hint={s.avg_r == null ? undefined : `${s.avg_r.toFixed(2)}R on ${s.n_r} trades`} />
          <Stat label="Total P&L" value={usd(s.total_pnl)} tone={tone(s.total_pnl)} />
          <Stat label="Fees paid" value={usd(s.total_fees)} hint="already inside the P&L" />
          <Stat label="Profit factor" value={s.profit_factor == null ? '—' : s.profit_factor.toFixed(2)} hint="wins ÷ losses, above 1 is profit" />
          <Stat label="Worst drawdown" value={usd(s.max_drawdown)} tone={s.max_drawdown < 0 ? 'red' : undefined} />
        </div>
        <p className="mt-3 text-xs text-zinc-500">{`Groups with fewer than ${need} trades are greyed out: too few to tell skill from luck. Cut a group only when it has lost over many trades.`}</p>
        </div>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        {GROUPS.map(([k, title, note]) => <GroupTable key={k} title={title} note={note} rows={groups[k] ?? []} />)}
      </div>
    </div>
  )
}

/** A separate app with its own engine and database: nothing here reads or changes the main signals, positions or
 *  settings. The app itself runs unchanged in a frame held by the app shell (so it keeps running on other pages);
 *  its saves are archived on the server. */
function BrainStatus() {
  const q = useQuery({ queryKey: ['pro-brain'], queryFn: getProBrain, refetchInterval: 15_000 })
  if (!q.data) return null
  const b = q.data
  const i = (b.info ?? {}) as { coin?: string; tf?: string; leverage?: number; autoTrade?: boolean; multiCoin?: boolean; scanCoins?: number }
  return b.alive ? (
    <p className="inline-flex items-center gap-2 text-xs text-emerald-300">
      <span className="size-2 rounded-full bg-emerald-400 animate-pulse-dot text-emerald-400" />
      {`Always-on brain: running · ${i.multiCoin ? `scanning ${i.scanCoins} coins` : i.coin ?? '?'} ${i.tf ?? ''} · ${i.leverage ?? '?'}× · auto-trade ${i.autoTrade ? 'on' : 'off'} · last heartbeat ${Math.round(b.seconds_ago ?? 0)}s ago`}
    </p>
  ) : (
    <p className="text-xs text-amber-300">Always-on brain: not running — Crypto Pro trades only while this page is open. Start the crypto-pro-brain service in Dockge to keep it on 24/7.</p>
  )
}

export default function CryptoPro() {
  const [params, setParams] = useSearchParams()
  const enabled = useQuery({ queryKey: ['pro-enabled'], queryFn: getProEnabled, refetchInterval: 60_000 })
  const p = params.get('tab')
  const tab = p === 'trades' || p === 'stats' ? p : 'app'
  const setTab = (v: 'app' | 'trades' | 'stats') => setParams(v === 'app' ? {} : { tab: v })
  if (enabled.data?.enabled === false) return (
    <Card>
      <EmptyState title="Crypto Pro is switched off">
        It is not trading anywhere: the always-on brain is idle and open pages are stopped. Its trades and settings are
        kept. Switch it back on in <Link to="/admin?tab=settings" className="text-emerald-300 underline">Admin → Advanced settings</Link> (Crypto Pro enabled).
      </EmptyState>
    </Card>
  )
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-zinc-50">Crypto Pro</h1>
          <p className="text-sm text-zinc-400">A separate short-term crypto simulator with its own database. Paper trades only.</p>
          <BrainStatus />
        </div>
        <div role="tablist" aria-label="Crypto Pro" className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
          {([['app', 'App'], ['trades', 'Saved trades'], ['stats', 'Stats']] as const).map(([v, label]) => (
            <button key={v} role="tab" type="button" aria-selected={tab === v} onClick={() => setTab(v)}
              className={clsx('rounded-md px-3 py-1.5 text-xs font-medium transition', tab === v ? 'bg-zinc-700 text-white' : 'text-zinc-400 hover:text-zinc-200')}>
              {label}
            </button>
          ))}
        </div>
      </div>
      {tab === 'trades' && <SavedTrades />}
      {tab === 'stats' && <ProStatsTab />}
    </div>
  )
}
