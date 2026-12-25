import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { createProBot, deleteProBot, getProBots, getProBrain, getProBreakdown, getProEnabled, getProPresets, getProTest, getProTrades, patchProBot } from '../lib/api'
import type { ProBot, ProBreakdown, ProGroupRow } from '../lib/types'
import { fmtPrice } from '../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, Skeleton, Stat } from '../components/ui'
import { useToast } from '../components/Toast'

const signed = (x: number | null | undefined) => (x == null ? '—' : `${x >= 0 ? '+' : '−'}${Math.abs(x).toFixed(2)}`)
const when = (ms: number) => new Date(ms).toLocaleString('en-US', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })

function SavedTrades({ bot }: { bot: string }) {
  const q = useQuery({ queryKey: ['pro-trades', bot], queryFn: () => getProTrades(bot), refetchInterval: 15_000 })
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
          <table aria-label="Crypto Pro trades" className="w-full sm:min-w-[760px] text-left text-sm">
            <thead className="text-xs text-zinc-400"><tr>
              <th className="px-3 py-2 font-medium">Closed</th><th className="px-3 py-2 font-medium">Symbol</th>
              <th className="px-3 py-2 font-medium">Side</th><th className="px-3 py-2 font-medium max-sm:hidden">Entry → exit</th>
              <th className="px-3 py-2 font-medium max-sm:hidden">Reason</th><th className="px-3 py-2 text-right font-medium">P&L</th>
              <th className="px-3 py-2 text-right font-medium max-sm:hidden">On margin</th>
            </tr></thead>
            <tbody className="divide-y divide-zinc-800/70">
              {trades.map((t) => (
                <tr key={`${t.id}-${t.exit_time}`}>
                  <td className="px-3 py-2 text-zinc-400">{when(t.exit_time)}</td>
                  <td className="px-3 py-2 font-semibold text-zinc-100">{t.symbol}<span className="ml-1 text-xs font-normal text-zinc-500">{t.interval} · {t.leverage}x{t.manual ? ' · manual' : ''}</span></td>
                  <td className="px-3 py-2">{t.direction > 0 ? <Badge tone="green">Long</Badge> : <Badge tone="violet">Short</Badge>}</td>
                  <td className="num px-3 py-2 text-zinc-300 max-sm:hidden">{fmtPrice(t.entry_price)} → {fmtPrice(t.exit_price)}</td>
                  <td className="px-3 py-2 text-zinc-400 max-sm:hidden">{t.reason}</td>
                  <td className={clsx('num px-3 py-2 text-right', t.trade_pnl >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{signed(t.trade_pnl)}</td>
                  <td className={clsx('num px-3 py-2 text-right max-sm:hidden', t.pnl_pct >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{signed(t.pnl_pct)}%</td>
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
    return <p className="text-sm text-zinc-300">{s.total_pnl >= 0 ? 'No losing trades yet. Keep watching.' : 'No winning trades yet.'}</p>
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
              <th className="px-2 py-1.5 font-medium"><span className="sr-only">Group</span></th><th className="px-2 py-1.5 text-right font-medium">Trades</th>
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
function ProStatsTab({ bot }: { bot: string }) {
  const q = useQuery({ queryKey: ['pro-breakdown', bot], queryFn: () => getProBreakdown(bot), refetchInterval: 30_000 })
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
function BrainStatus({ bot }: { bot: string }) {
  const q = useQuery({ queryKey: ['pro-brain', bot], queryFn: () => getProBrain(bot), refetchInterval: 15_000 })
  if (!q.data) return null
  const b = q.data
  const i = (b.info ?? {}) as { coin?: string; tf?: string; leverage?: number; autoTrade?: boolean; multiCoin?: boolean; scanCoins?: number }
  return b.alive ? (
    <p className="inline-flex items-center gap-2 text-xs text-emerald-300">
      <span className="size-2 rounded-full bg-emerald-400 animate-pulse-dot text-emerald-400" />
      {`Always-on brain: running · ${i.multiCoin ? `scanning ${i.scanCoins} coins` : i.coin ?? '?'} ${i.tf ?? ''} · ${i.leverage ?? '?'}× · auto-trade ${i.autoTrade ? 'on' : 'off'} · last heartbeat ${Math.round(b.seconds_ago ?? 0)}s ago`}
    </p>
  ) : (
    <p className="text-xs text-amber-300">Always-on brain: not running. Crypto Pro trades only while this page is open. Start the crypto-pro-brain service in Dockge to keep it on 24/7.</p>
  )
}


const coinName = (c?: string | null) => (c === 'XAUUSD' ? 'Gold' : (c ?? '?').replace('USDT', ''))

const month = (m: string) => new Date(`${m}-15`).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
const days = (x: number) => (x <= 1 ? 'within a day' : `after ${Math.round(x)} days`)
const small = (x: number, digits: number) => `${x < 0 ? '−' : '+'}${Math.abs(x).toFixed(digits)}%`

/** What the default rules did on real prices, before anyone waits for a bot to find out. */
function DefaultTested() {
  const t = useQuery({ queryKey: ['pro-test'], queryFn: getProTest, staleTime: Infinity }).data
  if (!t || t.passes) return null
  const d = t.timeframes['5m']
  return (
    <Card>
      <CardHeader title="The default rules lose money" right={<Badge tone="red">Failed our test</Badge>}
        sub={`This page’s own code, replayed on every minute from ${month(t.from)} to ${month(t.to)}, with ${t.coins.length} coins and ${d.all.trades.toLocaleString('en-US')} trades.`} />
      <div className="max-w-prose space-y-2 p-4 text-sm text-zinc-300">
        <p>The average trade lost {Math.abs(d.all.avg_pct_of_notional).toFixed(2)}% of the position after costs. At 40× that is{' '}
          <span className="text-rose-300">{Math.abs(d.all.avg_pct_of_balance).toFixed(0)}% of the balance</span>, about twenty times a day. A typical $1,000 was down to $500{' '}
          {days(d.days_to_half.median)} and to $100 {days(d.days_to_tenth.median)}.</p>
        <p>Without fees and slippage the average trade made {small(d.no_costs.avg_pct_of_notional, 3)}, so there is almost nothing under the costs to rescue. Candles of 1, 3 and 15 minutes gave the same answer.</p>
        <p className="text-xs text-zinc-500">Settings you change yourself weren’t tested. The bots are a simulator: use them to learn, not as a plan for real money.</p>
      </div>
    </Card>
  )
}

/** Create a bot from a preset, or copy another bot's settings. Every bot gets a fresh paper account. */
function NewBotForm({ bots, onDone, onCancel }: { bots: ProBot[]; onDone: (id: string) => void; onCancel?: () => void }) {
  const presets = useQuery({ queryKey: ['pro-presets'], queryFn: getProPresets })
  const [name, setName] = useState('')
  const [preset, setPreset] = useState('slow_trend')
  const [copyFrom, setCopyFrom] = useState('')
  const toast = useToast()
  const qc = useQueryClient()
  const create = useMutation({
    mutationFn: () => createProBot({ name: name.trim(), preset, ...(copyFrom ? { copy_from: copyFrom } : {}) }),
    onSuccess: (b) => { qc.invalidateQueries({ queryKey: ['pro-bots'] }); toast(`Bot “${b.name}” created`); onDone(b.id) },
    onError: (e) => toast(`Could not create the bot: ${(e as Error).message}`, 'error'),
  })
  return (
    <Card>
      <CardHeader title="New bot" sub="A separate Crypto Pro with its own balance, settings, admin panel, trades and stats." />
      <form className="space-y-4 p-4" onSubmit={(e) => { e.preventDefault(); if (name.trim()) create.mutate() }}>
        <label className="block text-sm">
          <span className="text-zinc-300">Name</span>
          <input value={name} onChange={(e) => setName(e.target.value)} maxLength={60} placeholder="e.g. Bitcoin slow trend"
            className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-zinc-100" />
        </label>
        <fieldset disabled={!!copyFrom} className={clsx('space-y-2', copyFrom && 'opacity-50')}>
          <legend className="text-sm text-zinc-300">Preset</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {(presets.data ?? []).map((p) => (
              <label key={p.id} className={clsx('cursor-pointer rounded-xl border p-3 text-sm transition',
                preset === p.id ? 'border-emerald-500/60 bg-emerald-500/5' : 'border-zinc-800 hover:border-zinc-700')}>
                <input type="radio" name="preset" value={p.id} checked={preset === p.id} onChange={() => setPreset(p.id)} className="sr-only" />
                <span className="font-medium text-zinc-100">{p.label}</span>
                <span className="ml-2 text-xs text-zinc-500">{coinName(p.coin)} {p.tf} · starts with ${p.start_balance.toLocaleString('en-US')}</span>
                <span className="mt-1 block text-xs text-zinc-400">{p.description}</span>
              </label>
            ))}
          </div>
        </fieldset>
        {bots.length > 0 && (
          <label className="block text-sm">
            <span className="text-zinc-300">Or copy the settings of</span>
            <select value={copyFrom} onChange={(e) => setCopyFrom(e.target.value)}
              className="mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-2 text-zinc-100">
              <option value="">No, use the preset</option>
              {bots.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
        )}
        <div className="flex gap-2">
          <Button type="submit" disabled={!name.trim() || create.isPending}>Create bot</Button>
          {onCancel && <Button variant="ghost" onClick={onCancel}>Cancel</Button>}
        </div>
      </form>
    </Card>
  )
}

function botStatus(b: ProBot) {
  if (!b.enabled) return <Badge tone="neutral">Paused</Badge>
  if (b.brain?.alive) return <Badge tone="green">Running 24/7</Badge>
  return <Badge tone="amber">Only while open</Badge>
}

const pct1 = (x: number | null | undefined) => {
  if (x == null) return '—'
  const r = Math.round(x * 10) / 10
  return `${r > 0 ? '+' : r < 0 ? '−' : ''}${Math.abs(r).toFixed(1)}%`
}

/** Every bot side by side: is any of them making money? */
function CompareBots({ bots, open }: { bots: ProBot[]; open: (id: string) => void }) {
  return (
    <Card>
      <CardHeader title="All bots" sub="Each bot trades its own paper account. The one to beat is holding its coin since the day it started. Click a bot to open it." />
      <div className="overflow-x-auto px-2 pb-2">
        <table aria-label="All bots" className="w-full sm:min-w-[820px] text-left text-sm">
          <thead className="text-xs text-zinc-400"><tr>
            <th className="px-2 py-1.5 font-medium">Bot</th><th className="px-2 py-1.5 font-medium">Status</th>
            <th className="px-2 py-1.5 text-right font-medium max-sm:hidden">Balance</th><th className="px-2 py-1.5 font-medium max-sm:hidden">Position</th>
            <th className="px-2 py-1.5 text-right font-medium max-sm:hidden">Trades</th><th className="px-2 py-1.5 text-right font-medium max-sm:hidden">Wins / needed</th>
            <th className="px-2 py-1.5 text-right font-medium">Return</th><th className="px-2 py-1.5 text-right font-medium">Holding the coin</th>
            <th className="px-2 py-1.5 text-right font-medium max-sm:hidden">P&L</th><th className="px-2 py-1.5 text-right font-medium max-sm:hidden">Worst drawdown</th>
          </tr></thead>
          <tbody className="divide-y divide-zinc-800/70">
            {bots.map((b) => {
              const st = b.stats
              return (
                <tr key={b.id} onClick={() => open(b.id)} className="cursor-pointer hover:bg-zinc-800/30">
                  <td className="px-2 py-2"><span className="font-medium text-zinc-100">{b.name}</span>
                    {b.coin && <span className="ml-1.5 text-xs text-zinc-500">{coinName(b.coin)} {b.tf}</span>}</td>
                  <td className="px-2 py-2">{botStatus(b)}</td>
                  <td className="num px-2 py-2 text-right max-sm:hidden">{usd(b.balance)}</td>
                  <td className="px-2 py-2 max-sm:hidden">{b.position ? `${b.position.direction > 0 ? 'Long' : 'Short'} ${coinName(b.position.symbol)}` : <span className="text-zinc-500">—</span>}</td>
                  <td className="num px-2 py-2 text-right max-sm:hidden">{st?.n ?? 0}</td>
                  <td className={clsx('num px-2 py-2 text-right max-sm:hidden', st && st.n >= 20 && st.win_rate != null && st.breakeven_win_rate != null
                    && (st.win_rate > st.breakeven_win_rate ? 'text-emerald-300' : 'text-rose-300'))}>
                    {pct(st?.win_rate)} / {pct(st?.breakeven_win_rate)}</td>
                  <td className={clsx('num px-2 py-2 text-right', b.return_pct != null && b.hold_pct != null && (b.return_pct > b.hold_pct ? 'text-emerald-300' : 'text-rose-300'))}>{pct1(b.return_pct)}</td>
                  <td className="num px-2 py-2 text-right text-zinc-400">{pct1(b.hold_pct)}</td>
                  <td className={clsx('num px-2 py-2 text-right max-sm:hidden', (st?.total_pnl ?? 0) > 0 && 'text-emerald-300', (st?.total_pnl ?? 0) < 0 && 'text-rose-300')}>{usd(st?.total_pnl)}</td>
                  <td className="num px-2 py-2 text-right max-sm:hidden">{usd(st?.max_drawdown)}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

/** The selected bot: rename, pause/resume, delete. */
function BotHeader({ bot, onDeleted }: { bot: ProBot; onDeleted: () => void }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [renaming, setRenaming] = useState(false)
  const [name, setName] = useState(bot.name)
  const refresh = () => qc.invalidateQueries({ queryKey: ['pro-bots'] })
  const patch = useMutation({ mutationFn: (p: { name?: string; enabled?: boolean }) => patchProBot(bot.id, p), onSuccess: refresh,
    onError: (e) => toast(`Error: ${(e as Error).message}`, 'error') })
  const del = useMutation({ mutationFn: () => deleteProBot(bot.id),
    onSuccess: () => { refresh(); toast(`Bot “${bot.name}” deleted`); onDeleted() } })
  return (
    <div className="flex flex-wrap items-center gap-2">
      {renaming ? (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { patch.mutate({ name: name.trim() }); setRenaming(false) } }}>
          <input aria-label="Bot name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} autoFocus
            className="rounded-lg border border-zinc-700 bg-zinc-900 px-2 py-1 text-sm text-zinc-100" />
          <Button size="sm" type="submit">Save</Button>
        </form>
      ) : <Button size="sm" variant="ghost" onClick={() => { setName(bot.name); setRenaming(true) }}>Rename</Button>}
      <Button size="sm" variant="secondary" onClick={() => patch.mutate({ enabled: !bot.enabled })}>
        {bot.enabled ? 'Pause bot' : 'Resume bot'}</Button>
      <Button size="sm" variant="danger" onClick={() => {
        if (window.confirm(`Delete the bot “${bot.name}” with all its trades and stats? This can’t be undone.`)) del.mutate()
      }}>Delete bot</Button>
    </div>
  )
}

type Tab = 'app' | 'trades' | 'stats'

export default function CryptoPro() {
  const [params, setParams] = useSearchParams()
  const enabled = useQuery({ queryKey: ['pro-enabled'], queryFn: getProEnabled, refetchInterval: 60_000 })
  const botsQ = useQuery({ queryKey: ['pro-bots'], queryFn: getProBots, refetchInterval: 15_000 })
  const [creating, setCreating] = useState(false)
  const botId = params.get('bot')
  const p = params.get('tab')
  const tab: Tab = p === 'trades' || p === 'stats' ? p : 'app'
  const open = (id: string | null, t: Tab = 'app') => { setCreating(false); setParams(id ? (t === 'app' ? { bot: id } : { bot: id, tab: t }) : {}) }
  if (enabled.data?.enabled === false) return (
    <Card>
      <EmptyState title="Crypto Pro is switched off">
        It is not trading anywhere: the always-on brain is idle and open pages are stopped. Its trades and settings are
        kept. Switch it back on in <Link to="/admin?tab=connections" className="text-accent underline underline-offset-2">Admin → Connections</Link> (Crypto Pro enabled).
      </EmptyState>
    </Card>
  )
  const bots = botsQ.data ?? []
  const bot = bots.find((b) => b.id === botId)
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-semibold text-zinc-50">Crypto Pro</h1>
        <p className="text-sm text-zinc-400">Separate trading bots, each with its own balance, settings and trades. Paper money only.</p>
      </div>
      {botsQ.isError && <Card><EmptyState title="Could not load the bots">{(botsQ.error as Error).message}</EmptyState></Card>}
      {botsQ.data && (
        <nav aria-label="Bots" className="flex flex-wrap items-center gap-1.5">
          <button type="button" onClick={() => open(null)} aria-current={!botId && !creating ? 'page' : undefined}
            className={clsx('rounded-lg px-3 py-1.5 text-xs font-medium transition', !botId && !creating ? 'bg-zinc-800 text-zinc-50 ring-1 ring-inset ring-zinc-700' : 'text-zinc-400 hover:text-zinc-200')}>
            All bots</button>
          {bots.map((b) => (
            <button key={b.id} type="button" onClick={() => open(b.id)} aria-current={b.id === botId ? 'page' : undefined}
              className={clsx('inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition',
                b.id === botId ? 'bg-zinc-800 text-zinc-50 ring-1 ring-inset ring-zinc-700' : 'text-zinc-400 hover:text-zinc-200')}>
              <span className={clsx('size-1.5 rounded-full', !b.enabled ? 'bg-zinc-600' : b.brain?.alive ? 'bg-emerald-400' : 'bg-amber-400')} />
              {b.name}
            </button>
          ))}
          <Button size="sm" variant="secondary" onClick={() => { setCreating(true); setParams({}) }}>+ New bot</Button>
        </nav>
      )}
      {botsQ.data && (creating || (!botId && !bots.length)) && <DefaultTested />}
      {creating && botsQ.data && <NewBotForm bots={bots} onDone={(id) => open(id)} onCancel={() => setCreating(false)} />}
      {!creating && botsQ.data && !botId && (bots.length ? <CompareBots bots={bots} open={open} /> : (
        <NewBotForm bots={bots} onDone={(id) => open(id)} />
      ))}
      {!creating && !botId && bots.length > 0 && <DefaultTested />}
      {!creating && botsQ.data && botId && !bot && (
        <Card><EmptyState title="This bot doesn’t exist any more">Pick another bot above or create a new one.</EmptyState></Card>
      )}
      {!creating && bot && (<>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-lg font-semibold text-zinc-100">{bot.name} {bot.coin && <span className="text-sm font-normal text-zinc-500">{coinName(bot.coin)} {bot.tf}</span>}</h2>
            {bot.enabled ? <BrainStatus bot={bot.id} /> : <p className="text-xs text-zinc-400">Paused, not trading. Its trades and settings are kept.</p>}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <BotHeader key={bot.id} bot={bot} onDeleted={() => open(null)} />
            <div role="tablist" aria-label="Crypto Pro" className="inline-flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
              {([['app', 'App'], ['trades', 'Saved trades'], ['stats', 'Stats']] as const).map(([v, label]) => (
                <button key={v} role="tab" type="button" aria-selected={tab === v} onClick={() => open(bot.id, v)}
                  className={clsx('rounded-md px-3 py-1.5 text-xs font-medium transition', tab === v ? 'bg-zinc-800 text-zinc-50 ring-1 ring-inset ring-zinc-700' : 'text-zinc-400 hover:text-zinc-200')}>
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>
        {tab === 'trades' && <SavedTrades bot={bot.id} />}
        {tab === 'stats' && <ProStatsTab bot={bot.id} />}
      </>)}
    </div>
  )
}
