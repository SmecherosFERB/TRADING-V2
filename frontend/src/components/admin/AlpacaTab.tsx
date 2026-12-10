import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import clsx from 'clsx'
import { getAlpacaStatus, sendAlpacaBuys } from '../../lib/api'
import type { AlpacaResult } from '../../lib/types'
import { fmtPrice } from '../../lib/format'
import { Badge, Button, Card, CardHeader, EmptyState, Skeleton, Stat } from '../ui'
import { useToast } from '../Toast'

const usd = (x?: number) => (x == null ? '—' : `${x < 0 ? '−' : ''}$${Math.abs(x).toLocaleString('en-US', { maximumFractionDigits: 2 })}`)
const TONE: Record<AlpacaResult['status'], 'green' | 'neutral' | 'red' | 'amber'> = { sent: 'green', 'already sent': 'neutral', skipped: 'amber', error: 'red' }

/** Alpaca paper trading: the stock BUYs as real orders on the user's free paper account (no real money). */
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
  if (q.isError) return <Card><EmptyState title="Could not load Alpaca">{(q.error as Error).message}</EmptyState></Card>
  if (!q.data) return <Skeleton className="h-48" />
  const st = q.data
  if (!st.enabled || !st.configured) return (
    <Card>
      <CardHeader title="Alpaca paper trading" sub="Send the stock BUYs as real orders to a free paper account: real fills and slippage, no real money." />
      <ol className="list-decimal space-y-1.5 p-4 pl-9 text-sm text-zinc-300">
        <li>Create a free account at alpaca.markets and open <b>Paper Trading</b>.</li>
        <li>On the paper dashboard, generate an <b>API key</b> (key ID and secret key).</li>
        <li>Paste both in <Link to="/admin?tab=settings" className="text-accent underline underline-offset-2">Advanced settings → Alpaca paper trading</Link> and switch it on.</li>
      </ol>
      <p className="px-4 pb-4 text-xs text-zinc-500">Only BUYs on stocks are sent, in whole shares, as bracket orders (entry, the plan’s stop, 2R target), valid for the next session. Shorts and crypto stay in the app. This app can only reach Alpaca’s paper address.</p>
    </Card>
  )
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Alpaca paper account" sub={st.auto ? 'Today’s BUYs are sent automatically after each stocks run.' : 'Send today’s BUYs with the button (or turn on “Send automatically” in Advanced settings).'}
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
      <div className="grid gap-4 lg:grid-cols-2">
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
