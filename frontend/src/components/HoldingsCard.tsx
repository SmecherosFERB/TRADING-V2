import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Link } from 'react-router'
import { getPortfolioTrades } from '../lib/api'
import { fmtPrice } from '../lib/format'
import { Card, CardHeader, EmptyState } from './ui'

const usd = (v: number) => `$${Math.round(v).toLocaleString('en-US')}`

/** What you hold for the portfolios (the trades you confirmed on Today), one line per fund or coin. */
export function HoldingsCard() {
  const d = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades }).data
  if (!d) return null
  if (!d.holdings.length) return (
    <Card>
      <CardHeader title="Portfolio holdings" />
      <EmptyState title="Nothing held yet">Place the trades listed on <Link to="/" className="text-zinc-200 underline decoration-zinc-600 underline-offset-2 hover:text-accent">Today</Link> at your broker, or just on paper, and confirm them there. From then on this page follows them.</EmptyState>
    </Card>
  )
  const total = d.holdings.reduce((a, h) => a + (h.value ?? 0), 0)
  const several = new Set(d.holdings.map((h) => h.key)).size > 1
  return (
    <Card>
      <CardHeader title={`Portfolio holdings (${d.holdings.length})`} sub={`${usd(total)} in all. No stop: they are sold when a weekly check says so, on Today.`} />
      <table aria-label="Portfolio holdings" className="w-full text-sm">
        <thead className="text-xs text-zinc-500"><tr>
          <th className="px-4 py-1.5 text-left font-medium">Hold</th><th className="px-2 py-1.5 text-right font-medium">Units</th>
          <th className="hidden px-2 py-1.5 text-right font-medium sm:table-cell">Price</th><th className="px-2 py-1.5 text-right font-medium">Value</th>
          <th className="px-4 py-1.5 text-right font-medium">Profit</th>
        </tr></thead>
        <tbody className="divide-y divide-zinc-800/70">{d.holdings.map((h) => (
          <tr key={`${h.key}-${h.symbol}`}>
            <td className="px-4 py-2 font-medium text-zinc-100">{h.symbol}{several && <span className="block text-xs font-normal text-zinc-500">{h.portfolio}</span>}</td>
            <td className="num px-2 py-2 text-right text-zinc-300">{h.qty.toLocaleString('en-US', { maximumFractionDigits: 6 })}</td>
            <td className="num hidden px-2 py-2 text-right text-zinc-300 sm:table-cell">{fmtPrice(h.price)}</td>
            <td className="num px-2 py-2 text-right text-zinc-200">{h.value == null ? '—' : usd(h.value)}</td>
            <td className={clsx('num px-4 py-2 text-right', h.profit >= 0.5 ? 'text-emerald-300' : h.profit <= -0.5 ? 'text-rose-300' : 'text-zinc-400')}>
              {h.profit >= 0.5 ? '+' : h.profit <= -0.5 ? '−' : ''}{usd(Math.abs(h.profit))}</td>
          </tr>))}</tbody>
      </table>
    </Card>
  )
}
