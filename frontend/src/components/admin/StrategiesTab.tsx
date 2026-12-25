import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Settings2 } from 'lucide-react'
import clsx from 'clsx'
import { getAdminSettings, getPortfolios, putAdminSettings, resetAdminSetting } from '../../lib/api'
import type { AdminField } from '../../lib/types'
import { Drawer } from '../Drawer'
import { Evidence } from '../PortfolioCards'
import { useToast } from '../Toast'
import { Badge, Button, Card, CardHeader, Skeleton } from '../ui'
import { SettingsTab } from './SettingsTab'

type Evid = { supported: boolean; text: string; label?: string }
type Info = { id: string; name: string; kind: 'Daily signals' | 'Portfolio'; what: string; evidence?: Evid }

/** The daily signals against random picks of the same day: 20 other listed stocks or coins, same exits and costs (scripts/twin_lab.py, 2026-12-23). */
const STRATEGIES: Info[] = [
  { id: 'pullback', name: 'Trend pullback', kind: 'Daily signals',
    what: 'Buys a pullback to the rising 20/50-day average inside an uptrend, on a reversal candle. Buy stop above the signal day.',
    evidence: { supported: false, label: 'No better than chance', text: '22,377 stock trades since 2008 made +0.08R each; random stocks bought at the same moment made +0.10R. The signal picks slightly worse than chance.' } },
  { id: 'high52', name: '52-week high breakout', kind: 'Daily signals',
    what: 'Buys a close above the 52-week high on 1.5× volume, closing near the day’s high. Enters at the next open.',
    evidence: { supported: false, label: 'No better than chance', text: 'Crypto: 323 trades, dead coins included, made +0.59R each; random coins bought the same day +0.34R. The difference could be luck (t 0.8), and since 2023 a trade made only +0.05R. Stocks are off: nothing was left after double costs.' } },
  { id: 'momentum_burst', name: 'Momentum burst', kind: 'Daily signals',
    what: 'Buys a big up day on volume out of a tight 10-day base. Enters at the next open.',
    evidence: { supported: false, label: 'No better than chance', text: 'Stocks: 14,106 trades made +0.08R each, random stocks of the same day +0.10R. Crypto: 4,883 trades +0.31R against +0.20R, which could be luck (t 0.7).' } },
  { id: 'momentum_portfolio', name: 'Momentum portfolio', kind: 'Portfolio',
    what: 'Holds the strongest stocks (12-month return, skipping the last month; monthly) and coins (4-week return; weekly), equal weight, cash while the market is below its 200-day average.' },
  { id: 'core_book', name: 'Core book', kind: 'Portfolio',
    what: 'Stocks, bonds, gold, commodities, real estate and two coins, held more the more of their 1, 3, 6 and 12-month trends are up and the calmer they are; plus US stocks cut back in stormy markets. Idle money earns T-bill interest. Checked weekly.' },
  { id: 'crypto_trend', name: 'Fast crypto trend', kind: 'Portfolio',
    what: 'Bitcoin and Ethereum, each held only while its 28-day return is positive, equal shares, checked weekly (Liu & Tsyvinski 2021). Reacts faster than the 200-day rule.' },
]

const pct = (x: number) => `${x >= 0 ? '+' : '−'}${Math.abs(x * 100).toFixed(1)}%`

function useValues(fields?: AdminField[]) {
  const map = new Map((fields ?? []).map((f) => [f.key, f.value]))
  return (k: string) => map.get(k) as number | boolean | string | undefined
}

/** Every strategy with its own switch and its own settings drawer; nothing one strategy sets reaches another. */
const TESTED = /^strategies\.(core_book|crypto_trend)\.(enabled|capital_pct|market_pct|rules)$|^strategies\.momentum_portfolio\.(enabled|markets\.\w+)$|\.money$/
const show = (x: unknown) => (x === true ? 'on' : x === false ? 'off' : typeof x === 'string' ? x : `${x}%`)

export function StrategiesTab() {
  const q = useQuery({ queryKey: ['admin-settings'], queryFn: getAdminSettings })
  const pf = useQuery({ queryKey: ['portfolios'], queryFn: getPortfolios })
  const qc = useQueryClient()
  const toast = useToast()
  const [open, setOpen] = useState<Info | null>(null)
  const v = useValues(q.data)
  const toggle = useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) => putAdminSettings({ [`strategies.${id}.enabled`]: on }),
    onSuccess: (d, { id, on }) => {
      qc.setQueryData(['admin-settings'], d)
      for (const k of ['signals', 'portfolios', 'positions']) qc.invalidateQueries({ queryKey: [k] })
      toast(`${STRATEGIES.find((s) => s.id === id)?.name} ${on ? 'on' : 'off'}`)
    },
    onError: (e) => toast(`Error: ${(e as Error).message}`, 'error'),
  })
  const tested = useMutation({
    mutationFn: async (keys: string[]) => {
      let last: AdminField[] = []
      for (const k of keys) last = await resetAdminSetting(k)
      return last
    },
    onSuccess: (d) => {
      qc.setQueryData(['admin-settings'], d)
      for (const k of ['signals', 'positions', 'portfolios', 'portfolio-trades', 'strategy-performance']) qc.invalidateQueries({ queryKey: [k] })
      toast('Your money is split as in the test')
    },
    onError: (e) => toast(`Error: ${(e as Error).message}`, 'error'),
  })
  const money = useMutation({
    mutationFn: ({ id, on }: { id: string; on: boolean }) => putAdminSettings({ [`strategies.${id}.money`]: on }),
    onSuccess: (d, { id, on }) => {
      qc.setQueryData(['admin-settings'], d)
      for (const k of ['signals', 'positions', 'strategy-performance']) qc.invalidateQueries({ queryKey: [k] })
      toast(`${STRATEGIES.find((s) => s.id === id)?.name}: ${on ? 'may use money' : 'watch only'}`)
    },
    onError: (e) => toast(`Error: ${(e as Error).message}`, 'error'),
  })
  if (!q.data) return <Skeleton className="h-96" />
  // what decides where the money goes; the whole-account test ran on the standard values of these
  const differs = q.data.filter((f) => TESTED.test(f.key) && f.value !== f.default)
  const funded = (id: string) => v(`strategies.${id}.money`) === true
  const on = (id: string) => v(`strategies.${id}.enabled`) === true
  const mp = 'strategies.momentum_portfolio'
  const shares = [
    on('momentum_portfolio') && v(`${mp}.markets.stocks`) ? Number(v(`${mp}.stocks.capital_pct`)) : 0,
    on('momentum_portfolio') && v(`${mp}.markets.crypto`) ? Number(v(`${mp}.crypto.capital_pct`)) : 0,
    on('core_book') ? Number(v('strategies.core_book.capital_pct')) : 0,
    on('crypto_trend') ? Number(v('strategies.crypto_trend.capital_pct')) : 0,
  ]
  const portfolioShare = shares.reduce((a, b) => a + b, 0)
  const signalRisk = STRATEGIES.filter((s) => s.kind === 'Daily signals' && on(s.id) && funded(s.id))
    .reduce((a, s) => a + Number(v(`strategies.${s.id}.risk.max_open_risk_pct`)), 0)

  const evidence = (s: Info): Evid | undefined => {
    if (s.evidence) return s.evidence
    const r = pf.data
    if (!r) return undefined
    if (s.id === 'crypto_trend') {
      if (!r.crypto_trend) return undefined
      const t = r.crypto_trend.research
      return { supported: t.supported, text: `Sharpe ${t.older_sharpe.toFixed(2)} / ${t.recent_sharpe.toFixed(2)} vs ${t.bh_older_sharpe.toFixed(2)} / ${t.bh_recent_sharpe.toFixed(2)} for buy & hold of BTC + ETH (older / recent); worst fall ${pct(t.max_dd)} vs ${pct(t.bh_max_dd)} — still deep, size it small.` }
    }
    if (s.id === 'core_book') {
      const t = r.core.research
      return { supported: t.supported, text: `Worst fall since 2007 ${pct(t.max_dd)} vs ${pct(t.bh_max_dd)} for SPY. On its own it earns less than SPY (Sharpe above T-bills ${t.older_sharpe.toFixed(2)} / ${t.recent_sharpe.toFixed(2)} vs ${t.bh_older_sharpe.toFixed(2)} / ${t.bh_recent_sharpe.toFixed(2)}, older / recent); nothing else we tested used the money better, and it falls half as deep.` }
    }
    const st = r.momentum.stocks_research, cr = r.momentum.crypto_research
    const bs = r.momentum.stocks_brake_research, bc = r.momentum.crypto_brake_research
    const brake = bs && bc ? ` Volatility brake: crypto ${bc.supported ? 'supported, on' : 'not supported'} (worst fall ${pct(bc.off_max_dd)} → ${pct(bc.max_dd)}); stocks ${bs.supported ? 'supported' : 'not supported, off'} (worst fall ${pct(bs.off_max_dd)} → ${pct(bs.max_dd)} but older Sharpe ${bs.older_sharpe.toFixed(2)} vs ${bs.off_older_sharpe.toFixed(2)}).` : ''
    return { supported: st.supported && cr.supported,
      label: st.supported !== cr.supported ? `${st.supported ? 'Stocks' : 'Crypto'} supported · ${st.supported ? 'crypto' : 'stocks'} not` : undefined,
      text: `Stocks ${st.supported ? 'supported' : 'not supported'} (${pct(st.older_cagr)} / ${pct(st.recent_cagr)} a year vs ${pct(st.universe_older_cagr)} / ${pct(st.universe_recent_cagr)} for the universe); crypto ${cr.supported ? 'supported' : 'not supported'} (${pct(cr.older_cagr)} / ${pct(cr.recent_cagr)} vs ${pct(cr.universe_older_cagr)} / ${pct(cr.universe_recent_cagr)} for Bitcoin, dead coins included, worst fall ${pct(cr.max_dd)}).${brake} Both are off by default.` }
  }

  const numbers = (s: Info) => {
    const p = `strategies.${s.id}`
    if (s.kind === 'Daily signals') {
      const markets = [v(`${p}.markets.stocks`) && 'stocks', v(`${p}.markets.crypto`) && 'crypto'].filter(Boolean).join(' + ') || 'no market'
      return `${markets} · ${v(`${p}.risk.per_trade_pct`)}% per trade · max ${v(`${p}.risk.max_open_risk_pct`)}% open · ${v(`${p}.risk.max_positions`)} positions · exit ${v(`${p}.plan.exit_mode`)} (stocks) / ${v(`${p}.crypto.plan.exit_mode`)} (crypto)`
    }
    if (s.id === 'momentum_portfolio') {
      const part = (m: string) => v(`${p}.markets.${m}`) ? `${m} ${v(`${p}.${m}.capital_pct`)}% · ${v(`${p}.${m}.holdings`)} holdings · ${v(`${p}.${m}.rebalance`)}${Number(v(`${p}.${m}.vol_target_pct`)) > 0 ? ` · brake ${v(`${p}.${m}.vol_target_pct`)}%` : ''}` : null
      return [part('stocks'), part('crypto')].filter(Boolean).join('  |  ') || 'no market'
    }
    if (s.id === 'crypto_trend') {
      const coins = ['BTC', 'ETH'].filter((c) => v(`${p}.assets.${c}`) === true).join(' + ') || 'no coin'
      return `${v(`${p}.capital_pct`)}% of capital · ${coins} · ${v(`${p}.lookback_days`)}-day return · weekly`
    }
    if (v(`${p}.rules`) === 'simple') return `${v(`${p}.capital_pct`)}% of capital · simple mix: 60% US stocks, 40% US bonds · about one order a year`
    return `${v(`${p}.capital_pct`)}% of capital · 10 markets + T-bills · weekly${Number(v(`${p}.market_pct`)) > 0 ? ` · ${v(`${p}.market_pct`)}% always in SPY` : ''}`
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Your capital across the strategies"
          sub="Each strategy has its own budget and limits; none of them can use another one’s." />
        <div className="grid grid-cols-1 gap-4 p-4 sm:grid-cols-3">
          <div><div className="text-xs text-zinc-400">Portfolios</div>
            <div className={clsx('num text-lg font-semibold', portfolioShare > 100 ? 'text-rose-300' : 'text-zinc-100')}>{portfolioShare}% of capital</div>
            <div className="text-xs text-zinc-500">momentum stocks {shares[0]}% · crypto {shares[1]}% · core {shares[2]}% · fast crypto {shares[3]}%</div></div>
          <div><div className="text-xs text-zinc-400">Daily signals</div>
            <div className="num text-lg font-semibold text-zinc-100">{signalRisk > 0 ? `≤ ${Math.round(signalRisk * 10) / 10}% at risk` : 'No money'}</div>
            <div className="text-xs text-zinc-500">{signalRisk > 0 ? 'their max open risk added up (money lost if every stop hit)' : 'watch only: tracked, no money on them'}</div></div>
          <div><div className="text-xs text-zinc-400">Strategies on</div>
            <div className="num text-lg font-semibold text-zinc-100">{STRATEGIES.filter((s) => on(s.id)).length} of {STRATEGIES.length}</div></div>
        </div>
        {signalRisk > 0 && portfolioShare > 95 && portfolioShare <= 100 && (
          <p role="note" className="px-4 pb-4 text-sm text-amber-300">The portfolios hold {portfolioShare}% of your capital, so the signals find almost no free cash. Lower the Core book’s share to give them some.</p>)}
        {portfolioShare > 100 && <p role="alert" className="px-4 pb-4 text-sm text-rose-300">The portfolios want more than 100% of your capital — lower a capital share.</p>}
      </Card>
      {differs.length > 0 && (
        <div role="note" className="surface flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-sm text-amber-300">
          <p className="max-w-3xl">Your split is not the one we tested, so the whole-account test does not describe it:{' '}
            {differs.map((f) => `${f.group}: ${f.label} is ${show(f.value)}, tested ${show(f.default)}`).join('; ')}.</p>
          <Button size="sm" variant="secondary" disabled={tested.isPending} onClick={() => tested.mutate(differs.map((f) => f.key))}>Use the tested split</Button>
        </div>
      )}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {STRATEGIES.map((s) => {
          const ev = evidence(s)
          return (
            <Card key={s.id} className={clsx(!on(s.id) && 'opacity-70')}>
              <div className="flex items-start justify-between gap-3 border-b border-zinc-800/80 px-4 py-3">
                <div>
                  <h3 className="text-sm font-semibold text-zinc-100">{s.name}</h3>
                  <div className="mt-1 flex flex-wrap gap-1.5"><Badge tone={s.kind === 'Portfolio' ? 'blue' : 'violet'}>{s.kind}</Badge>
                    {ev && <Evidence supported={ev.supported} title={ev.text} label={ev.label} />}</div>
                </div>
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-zinc-300">
                  <input type="checkbox" role="switch" aria-label={`${s.name} on`} checked={on(s.id)} className="size-5 accent-[var(--color-accent)]"
                    onChange={(e) => toggle.mutate({ id: s.id, on: e.target.checked })} />
                  {on(s.id) ? 'On' : 'Off'}
                </label>
              </div>
              <div className="space-y-2 p-4">
                <p className="text-sm text-zinc-300">{s.what}</p>
                <p className="num text-xs text-zinc-400">{numbers(s)}</p>
                {ev && <p className="text-xs text-zinc-500">Our check: {ev.text}</p>}
                {s.kind === 'Daily signals' && (
                  <label className="flex cursor-pointer items-center gap-2 text-xs text-zinc-300">
                    <input type="checkbox" role="switch" aria-label={`Put money on ${s.name}`} checked={funded(s.id)} className="size-4 accent-[var(--color-accent)]"
                      onChange={(e) => money.mutate({ id: s.id, on: e.target.checked })} />
                    Put money on it <span className="text-zinc-500">{funded(s.id) ? '(its signals become BUYs)' : '(off: watch only)'}</span>
                  </label>
                )}
                <Button size="sm" variant="secondary" onClick={() => setOpen(s)}><Settings2 className="size-3.5" />Settings</Button>
              </div>
            </Card>
          )
        })}
      </div>
      <Drawer open={!!open} title={open ? `${open.name} — settings` : ''} onClose={() => setOpen(null)}
        sub="Only this strategy reads these settings. Changes apply from the next run.">
        {open && <SettingsTab strategy={open.id} />}
      </Drawer>
    </div>
  )
}
