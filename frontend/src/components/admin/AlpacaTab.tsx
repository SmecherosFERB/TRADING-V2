import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import clsx from 'clsx'
import { getAlpacaStatus, sendAlpacaBuys, sendAlpacaPortfolios, syncAlpacaFills } from '../../lib/api'
import type { AlpacaResult } from '../../lib/types'
import { fmtPrice } from '../../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, Skeleton, Stat } from '../ui'
import { useToast } from '../Toast'

const usd = (x?: number) => (x == null ? '—' : `${x < 0 ? '−' : ''}$${Math.abs(x).toLocaleString('en-US', { maximumFractionDigits: 2 })}`)
const TONE: Record<AlpacaResult['status'], 'green' | 'neutral' | 'red' | 'amber'> = { sent: 'green', 'already sent': 'neutral', skipped: 'amber', error: 'red' }

/** Alpaca paper trading: the stock BUYs as real orders on the user's free paper account (no real money). */
const PF_NAME: Record<string, string> = {
  core_book: 'Core book', crypto_trend: 'Fast crypto trend',
  'momentum_portfolio:crypto': 'Momentum — crypto', 'momentum_portfolio:stocks': 'Momentum — stocks',
}

export function AlpacaTab() {
  const q = useQuery({ queryKey: ['alpaca'], queryFn: getAlpacaStatus, refetchInterval: 60_000 })
  const qc = useQueryClient()
  const toast = useToast()
  const send = useMutation({
    mutationFn: sendAlpacaBuys,
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['alpaca'] })
      const n = d.results.filter((r) => r.status === 'sent').length
      const errs = d.results.filter((r) => r.status === 'error')
      toast(d.results.length ? `${n} order${n === 1 ? '' : 's'} sent to Alpaca${errs.length ? `, ${errs.length} refused` : ''}` : 'No stock BUYs today', errs.length ? 'error' : 'ok')
    },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const sync = useMutation({
    mutationFn: syncAlpacaFills,
    onSuccess: (d) => {
      for (const k of ['alpaca', 'positions']) qc.invalidateQueries({ queryKey: [k] })
      toast(d.opened || d.closed ? `Fills read: ${d.opened} position${d.opened === 1 ? '' : 's'} opened, ${d.closed} closed` : 'No new fills')
    },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  const pf = useMutation({
    mutationFn: sendAlpacaPortfolios,
    onSuccess: (d) => {
      qc.invalidateQueries({ queryKey: ['alpaca'] })
      const ok = d.results.filter((r) => r.status === 'sent').length
      const bad = d.results.filter((r) => r.status === 'error')
      toast(d.results.length ? `${ok} portfolio order${ok === 1 ? '' : 's'} sent${bad.length ? `, ${bad.length} refused (${bad.map((r) => r.symbol).join(', ')})` : ''}` : 'No new rebalance to send', bad.length ? 'error' : 'ok')
    },
    onError: (e) => toast((e as Error).message, 'error'),
  })
  if (q.isError) return <Card><EmptyState title="Could not load Alpaca">{(q.error as Error).message}</EmptyState></Card>
  if (!q.data) return <Skeleton className="h-48" />
  const st = q.data
  if (!st.enabled || !st.configured) return (
    <Card>
      <CardHeader title="Alpaca paper trading" sub="The portfolios traded for you in a free paper account: real fills and real costs, no real money." />
      <ol className="list-decimal space-y-1.5 p-4 pl-9 text-sm text-zinc-300">
        <li>Create a free account at alpaca.markets and open <b>Paper Trading</b>.</li>
        <li>On the paper dashboard, generate an <b>API key</b> (key ID and secret key).</li>
        <li>Paste both in the Alpaca fields below, switch it on, and switch on “Trade the portfolios too”.</li>
      </ol>
      <p className="px-4 pb-4 text-xs text-zinc-500">Portfolio trades go out after the run that asks for them: ETFs as fractional orders for the next open, coins at once. Signals you put money on go as bracket orders, whole shares only. This app can only reach Alpaca’s paper address.</p>
    </Card>
  )
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Alpaca paper account" sub={st.auto ? 'Today’s BUYs are sent automatically after each stocks run.' : 'Send today’s BUYs with the button (or turn on “Send automatically” below).'}
          right={<Button size="sm" onClick={() => send.mutate()} disabled={send.isPending}>Send today’s BUYs now</Button>} />
        {st.error ? <p className="p-4 text-sm text-rose-300">{st.error}</p> : (
          <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-4">
            <Stat label="Equity" value={usd(st.account?.equity)} />
            <Stat label="Cash" value={usd(st.account?.cash)} />
            <Stat label="Buying power" value={usd(st.account?.buying_power)} />
            <Stat label="Account" value={st.account?.status ?? '—'} hint="paper money" />
          </div>
        )}
      </Card>
      <Card>
        <CardHeader title="Portfolios on Alpaca"
          sub={st.trade_portfolios ? 'Each new rebalance of the Core book and the crypto portfolios is sent after the run that makes it. Each portfolio trades only what it bought itself.' : 'Off: turn on “Trade the portfolios too” below to give the portfolios real paper fills as well.'}
          right={<Button size="sm" variant="secondary" onClick={() => pf.mutate()} disabled={pf.isPending}>Send rebalances now</Button>} />
        {!st.portfolios?.holdings.length ? <p className="p-4 text-sm text-zinc-500">Nothing bought for the portfolios yet.</p> : (
          <table aria-label="Portfolio holdings at Alpaca" className="w-full text-sm">
            <thead className="text-xs text-zinc-400"><tr><th className="px-4 py-1.5 text-left font-medium">Portfolio</th><th className="px-2 py-1.5 text-left font-medium">Symbol</th>
              <th className="px-2 py-1.5 text-right font-medium">Units</th><th className="px-4 py-1.5 text-right font-medium">Rebalance sent</th></tr></thead>
            <tbody className="divide-y divide-zinc-800/70">{st.portfolios.holdings.map((h) => (
              <tr key={h.key + h.symbol}><td className="px-4 py-1.5 text-zinc-300">{PF_NAME[h.key] ?? h.key}</td>
                <td className="px-2 py-1.5 font-medium text-zinc-100">{h.symbol}</td><td className="num px-2 py-1.5 text-right">{h.qty}</td>
                <td className="num px-4 py-1.5 text-right text-zinc-400">{st.portfolios?.last_sent[h.key] ?? '—'}</td></tr>
            ))}</tbody>
          </table>
        )}
        {!!st.portfolios?.fills?.length && (<>
          <p className="border-t border-zinc-800/80 px-4 py-3 text-xs text-zinc-400">What trading really cost, next to the market’s price at that moment: {(['stocks', 'crypto'] as const).map((m) => {
            const c = st.portfolios!.costs?.[m]
            return c?.n ? `${m === 'stocks' ? 'ETFs' : 'coins'} ${(c.avg_pct ?? 0).toFixed(2)}% a trade (${c.n} fills)` : null
          }).filter(Boolean).join(', ') || 'measured when the day’s prices arrive'}.</p>
          <table aria-label="Portfolio fills at Alpaca" className="w-full text-sm">
            <thead className="text-xs text-zinc-400"><tr><th className="px-4 py-1.5 text-left font-medium">Filled</th><th className="px-2 py-1.5 text-left font-medium">Trade</th>
              <th className="px-2 py-1.5 text-right font-medium">Units</th><th className="px-2 py-1.5 text-right font-medium">Price</th><th className="px-4 py-1.5 text-right font-medium">Cost</th></tr></thead>
            <tbody className="divide-y divide-zinc-800/70">{st.portfolios.fills.slice(0, 12).map((f) => (
              <tr key={f.client_order_id}><td className="num px-4 py-1.5 text-xs text-zinc-400">{(f.filled_at ?? '').slice(0, 10)}</td>
                <td className="px-2 py-1.5"><span className={f.side === 'buy' ? 'text-emerald-300' : 'text-rose-300'}>{f.side === 'buy' ? 'Buy' : 'Sell'}</span> <span className="font-medium text-zinc-100">{f.symbol}</span></td>
                <td className="num px-2 py-1.5 text-right">{f.filled_qty}</td><td className="num px-2 py-1.5 text-right">{fmtPrice(f.price)}</td>
                <td className="num px-4 py-1.5 text-right text-zinc-400">{f.cost_pct == null ? '—' : `${f.cost_pct.toFixed(2)}%`}</td></tr>
            ))}</tbody>
          </table></>)}
      </Card>
      <Card>
        <CardHeader title="Fills and slippage"
          sub="After each stocks run the app reads its orders back: a filled entry becomes a position on the Positions page at its real price; a filled stop or target closes it. Positions you record yourself are never changed."
          right={<Button size="sm" variant="secondary" onClick={() => sync.mutate()} disabled={sync.isPending}>Read fills now</Button>} />
        {!st.slippage?.n ? <p className="p-4 text-sm text-zinc-500">No fills yet. Slippage is measured from the first filled order.</p> : (
          <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3">
            <Stat label="Fills measured" value={st.slippage.n} />
            <Stat label="Average entry slippage" value={`${(st.slippage.avg_pct ?? 0) >= 0 ? '+' : '−'}${Math.abs(st.slippage.avg_pct ?? 0).toFixed(2)}%`}
              hint={st.slippage.avg_r == null ? undefined : `${st.slippage.avg_r >= 0 ? '+' : '−'}${Math.abs(st.slippage.avg_r).toFixed(2)}R vs the plan’s entry`} />
            <Stat label="Suggested stock cost" value={st.slippage.suggested_cost == null ? '—' : st.slippage.suggested_cost.toFixed(4)}
              hint={st.slippage.suggested_cost == null ? `after 30 fills (${st.slippage.n} so far)` : 'slippage both ways; set it in Settings → Costs'} />
          </div>
        )}
      </Card>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title={`Positions at Alpaca (${st.positions.length})`} />
          {!st.positions.length ? <p className="p-4 text-sm text-zinc-500">No open positions.</p> : (
            <table aria-label="Alpaca positions" className="w-full text-sm">
              <thead className="text-xs text-zinc-400"><tr><th className="px-4 py-1.5 text-left font-medium">Symbol</th><th className="px-2 py-1.5 text-right font-medium">Shares</th><th className="px-2 py-1.5 text-right font-medium">Avg price</th><th className="px-4 py-1.5 text-right font-medium">P&L</th></tr></thead>
              <tbody className="divide-y divide-zinc-800/70">{st.positions.map((p) => (
                <tr key={p.symbol}><td className="px-4 py-1.5 font-medium text-zinc-100">{p.symbol}</td><td className="num px-2 py-1.5 text-right">{p.qty}</td>
                  <td className="num px-2 py-1.5 text-right">{fmtPrice(p.avg_entry_price)}</td>
                  <td className={clsx('num px-4 py-1.5 text-right', p.unrealized_pl >= 0 ? 'text-emerald-300' : 'text-rose-300')}>{usd(p.unrealized_pl)}</td></tr>
              ))}</tbody>
            </table>
          )}
        </Card>
        <Card>
          <CardHeader title="Sent from this app" sub="Each signal is sent once." />
          {!st.sent.length ? <p className="p-4 text-sm text-zinc-500">Nothing sent yet.</p> : (
            <table aria-label="Sent to Alpaca" className="w-full text-sm">
              <tbody className="divide-y divide-zinc-800/70">{st.sent.map((r) => (
                <tr key={r.signal_id}><td className="px-4 py-1.5"><Link to={`/signal/${r.signal_id}`} className="font-medium text-zinc-100 hover:underline">{r.symbol}</Link>
                  {r.qty && <span className="ml-1.5 text-xs text-zinc-500">{r.qty} shares</span>}</td>
                  <td className="px-2 py-1.5"><Badge tone={TONE[r.status]}>{r.status}</Badge></td>
                  <td className="px-4 py-1.5 text-xs text-zinc-500">{r.reason ?? ''}</td></tr>
              ))}</tbody>
            </table>
          )}
        </Card>
      </div>
      {st.orders.length > 0 && (
        <Card>
          <CardHeader title="Recent orders at Alpaca" />
          <div className="overflow-x-auto px-2 pb-2">
            <table aria-label="Alpaca orders" className="w-full min-w-[640px] text-sm">
              <thead className="text-xs text-zinc-400"><tr><th className="px-2 py-1.5 text-left font-medium">Symbol</th><th className="px-2 py-1.5 text-left font-medium">Side / type</th><th className="px-2 py-1.5 text-right font-medium">Qty</th><th className="px-2 py-1.5 text-left font-medium">Status</th><th className="px-2 py-1.5 text-right font-medium">Filled at</th></tr></thead>
              <tbody className="divide-y divide-zinc-800/70">{st.orders.map((o) => (
                <tr key={o.id}><td className="px-2 py-1.5 font-medium text-zinc-100">{o.symbol}</td><td className="px-2 py-1.5 text-zinc-400">{o.side} {o.type}</td>
                  <td className="num px-2 py-1.5 text-right">{o.qty}</td><td className="px-2 py-1.5 text-zinc-300">{o.status}</td>
                  <td className="num px-2 py-1.5 text-right">{o.filled_avg_price ? fmtPrice(Number(o.filled_avg_price)) : '—'}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  )
}
