import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Download } from 'lucide-react'
import { getYourTrades, tradesCsvUrl } from '../lib/api'
import { fmtDate, fmtPrice } from '../lib/format'
import { Fold } from './Fold'
import { buttonClass } from './ui'

const cents = (x: number) => Math.abs(x).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const signed = (x: number) => `${x < 0 ? '−' : x > 0 ? '+' : ''}$${cents(x)}`
const tone = (x: number) => (x > 0 ? 'text-emerald-400' : x < 0 ? 'text-rose-400' : 'text-zinc-400')
const LATEST = 8

/** For your own books: what each year's sales made, and every trade in a file. */
export function TradesByYear() {
  const d = useQuery({ queryKey: ['positions', 'trades'], queryFn: getYourTrades }).data
  if (!d?.trades.length) return null
  return (
    <Fold title="Trades and profit by year" note={`${d.trades.length} ${d.trades.length === 1 ? 'trade' : 'trades'}`}>
      <table aria-label="Profit by year" className="w-full max-w-lg text-sm">
        <thead><tr className="text-xs text-zinc-500">
          <th className="py-1.5 text-left font-medium">Year</th><th className="py-1.5 text-right font-medium">Trades</th>
          <th className="py-1.5 text-right font-medium">Funds, stocks</th><th className="py-1.5 text-right font-medium">Coins</th>
        </tr></thead>
        <tbody>
          {d.years.map((y) => (
            <tr key={y.year} className="num border-t border-zinc-800/60">
              <td className="py-2 font-medium text-zinc-100">{y.year}</td>
              <td className="py-2 text-right text-zinc-300">{y.trades}</td>
              <td className={clsx('py-2 text-right', tone(y.stocks))}>{signed(y.stocks)}</td>
              <td className={clsx('py-2 text-right', tone(y.crypto))}>{signed(y.crypto)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 max-w-prose text-xs text-zinc-500">
        Profit of what you sold in that year, against the average price you paid. Dividends, interest and your broker’s fees aren’t in it, and
        your country may count in another way: for tax, go by your broker’s yearly statement.
      </p>
      <table aria-label="Latest trades" className="mt-4 w-full max-w-2xl text-sm">
        <caption className="pb-1 text-left text-xs text-zinc-500">
          {d.trades.length > LATEST ? `The latest ${LATEST}; the file has all of them` : 'All your trades'}
        </caption>
        <tbody>
          {d.trades.slice(0, LATEST).map((t, i) => (
            <tr key={i} className="border-t border-zinc-800/60">
              <td className="py-1.5 pr-2 text-zinc-400">{fmtDate(t.on)}</td>
              <td className="py-1.5 pr-2 text-zinc-300"><span className="capitalize">{t.side}</span> <span className="font-medium text-zinc-100">{t.symbol}</span></td>
              <td className="num py-1.5 pr-2 text-right text-zinc-400 max-sm:hidden">{t.units.toLocaleString('en-US', { maximumFractionDigits: 6 })} at {fmtPrice(t.price)}</td>
              <td className="num py-1.5 text-right text-zinc-200">${cents(t.amount)}</td>
              <td className={clsx('num w-24 py-1.5 text-right', tone(t.profit ?? 0))}>{t.profit == null ? '' : signed(t.profit)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <a href={tradesCsvUrl} download className={clsx(buttonClass('secondary', 'sm'), 'mt-4')}><Download className="size-4" />Download all trades (CSV)</a>
    </Fold>
  )
}
