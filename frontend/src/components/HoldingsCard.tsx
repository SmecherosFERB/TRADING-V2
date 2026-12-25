import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Link } from 'react-router'
import { getAccountEquity, getPortfolioTrades } from '../lib/api'
import { fmtPrice } from '../lib/format'
import { ASSET_NAME } from '../lib/labels'
import { Card, CardHeader, EmptyState } from './ui'

const usd = (v: number) => `$${Math.round(v).toLocaleString('en-US')}`

/** What you hold for the portfolios (the trades you confirmed on Today), one line per fund or coin. */
export function HoldingsCard() {
  const d = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades }).data
  const account = useQuery({ queryKey: ['positions', 'equity'], queryFn: getAccountEquity }).data
  if (!d) return null
  if (!d.holdings.length) return (
    <Card>
      <CardHeader title="Portfolio holdings" />
      <EmptyState title="Nothing held yet">Place the trades listed on <Link to="/" className="text-zinc-200 underline decoration-zinc-600 underline-offset-2 hover:text-accent">Today</Link> at your broker, or just on paper, and confirm them there. From then on this page follows them.</EmptyState>
    </Card>
  )
  const total = d.holdings.reduce((a, h) => a + (h.value ?? 0), 0)
  const several = new Set(d.holdings.map((h) => h.key)).size > 1
  const rows = [...d.holdings].sort((a, b) => (b.value ?? 0) - (a.value ?? 0))
  const share = (v: number | null) => (v == null || !account?.value ? null : `${((v / account.value) * 100).toFixed(1)}%`)
  // the rest of the account; unknown while it also holds signals, or when a price is missing
  const cash = account && account.positions_open === d.holdings.length && d.holdings.every((h) => h.value != null) ? account.value - total : null
  const over = cash != null && cash < -Math.max(5, account!.value * 0.005)
  return (
    <Card>
      <CardHeader title={`Portfolio holdings (${d.holdings.length})`} sub={`${usd(total)} in all. No stop: they are sold when a weekly check says so, on Today.`} />
      <div className="overflow-x-auto"><table aria-label="Portfolio holdings" className="w-full text-sm max-[359px]:text-xs">
        <thead className="text-xs text-zinc-500"><tr>
          <th className="px-4 py-1.5 text-left font-medium">Hold</th><th className="px-2 py-1.5 text-right font-medium">Units</th>
          <th className="hidden px-2 py-1.5 text-right font-medium sm:table-cell">Price</th><th className="px-2 py-1.5 text-right font-medium">Value</th>
          <th className="hidden px-2 py-1.5 text-right font-medium sm:table-cell">Of your account</th>
          <th className="px-4 py-1.5 text-right font-medium">Profit</th>
        </tr></thead>
        <tbody className="divide-y divide-zinc-800/70">
          {rows.map((h) => (
            <tr key={`${h.key}-${h.symbol}`}>
              <td className="px-4 py-2 font-medium text-zinc-100"><Link to={`/look?symbol=${encodeURIComponent(h.stands_for ?? h.symbol)}&market=${h.market === 'crypto' ? 'crypto' : 'stocks'}`} className="underline-offset-2 hover:underline">{h.symbol}</Link>
                <span className="block text-xs font-normal text-zinc-500">{[ASSET_NAME[h.stands_for ?? h.symbol], several && h.portfolio].filter(Boolean).join(', ')}</span></td>
              <td className="num px-2 py-2 text-right text-zinc-300">{h.qty.toLocaleString('en-US', { maximumFractionDigits: h.qty < 1 ? 6 : 4 })}</td>
              <td className="num hidden px-2 py-2 text-right text-zinc-300 sm:table-cell">{fmtPrice(h.price)}</td>
              <td className="num px-2 py-2 text-right text-zinc-200">{h.value == null ? '—' : usd(h.value)}
                <span className="block text-xs text-zinc-500 sm:hidden">{share(h.value)}</span></td>
              <td className="num hidden px-2 py-2 text-right text-zinc-300 sm:table-cell">{share(h.value)}</td>
              <td className={clsx('num px-4 py-2 text-right', h.profit >= 0.5 ? 'text-emerald-300' : h.profit <= -0.5 ? 'text-rose-300' : 'text-zinc-400')}>
                {h.profit >= 0.5 ? '+' : h.profit <= -0.5 ? '−' : ''}{usd(Math.abs(h.profit))}</td>
            </tr>))}
          {cash != null && !over && (
            <tr>
              <td className="px-4 py-2 font-medium text-zinc-100">Cash<span className="block text-xs font-normal text-zinc-500">not invested</span></td>
              <td className="px-2 py-2" /><td className="hidden px-2 py-2 sm:table-cell" />
              <td className="num px-2 py-2 text-right text-zinc-200">{usd(Math.max(0, cash))}<span className="block text-xs text-zinc-500 sm:hidden">{share(Math.max(0, cash))}</span></td>
              <td className="num hidden px-2 py-2 text-right text-zinc-300 sm:table-cell">{share(Math.max(0, cash))}</td><td className="px-4 py-2" />
            </tr>
          )}
        </tbody>
      </table></div>
      {over && (
        <p role="note" className="border-t border-zinc-800/80 px-4 py-3 text-xs text-amber-300">
          These holdings are worth {usd(-cash!)} more than the account. If you added money, enter it above, under “Money added or taken out”, or the results will be wrong. If you left out a sale, nothing is needed: the next lists make up for it.
        </p>
      )}
    </Card>
  )
}
