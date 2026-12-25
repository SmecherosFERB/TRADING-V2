import { useMutation, useQueryClient } from '@tanstack/react-query'
import clsx from 'clsx'
import { putAdminSettings } from '../lib/api'
import type { AccountEquity } from '../lib/types'
import { fmtDate } from '../lib/format'
import { Fold } from './Fold'
import { useToast } from './Toast'

const NAMES: Record<string, string> = { USD: 'US dollar (nothing to convert)', EUR: 'Euro', RON: 'Romanian leu', GBP: 'British pound', CHF: 'Swiss franc', PLN: 'Polish zloty', HUF: 'Hungarian forint', CZK: 'Czech koruna', SEK: 'Swedish krona', NOK: 'Norwegian krone', DKK: 'Danish krone' }
const tone = (x: number) => (x > 0 ? 'text-emerald-400' : x < 0 ? 'text-rose-400' : 'text-zinc-400')
const signed = (x: number, text: string) => `${x > 0 ? '+' : x < 0 ? '−' : ''}${text}`
const pct = (x: number) => signed(Math.round(x * 10), `${Math.abs(x).toFixed(1)}%`)
export const inCurrency = (x: number, currency: string) => new Intl.NumberFormat('en-US', { style: 'currency', currency, maximumFractionDigits: 0 }).format(Math.abs(x))

/** scripts/currency_lab.py (2026-12-25): a year, and the worst fall between month ends, of the Core book without coins. */
const PAST: Record<string, { since: string; own: [number, number]; usd: [number, number] }> = {
  EUR: { since: '1999', own: [7.7, 24], usd: [7.6, 15] },
  RON: { since: '2005', own: [10.0, 13], usd: [7.3, 15] },
}

/** The account in the money you live on, and how much of the change was the dollar's doing. */
export function OwnCurrency({ d }: { d: AccountEquity }) {
  const qc = useQueryClient(), toast = useToast()
  const chosen = d.currency ?? 'USD', own = d.own, past = PAST[chosen]
  const save = useMutation({
    mutationFn: (currency: string) => putAdminSettings({ 'account.currency': currency }),
    onSuccess: () => void qc.invalidateQueries(),
    onError: (e: Error) => toast(e.message, 'error'),
  })
  return (
    <Fold title="In your own currency" note={own ? inCurrency(own.value, own.currency) : chosen === 'USD' ? 'not set' : chosen}>
      <label className="flex flex-wrap items-center gap-2 text-sm text-zinc-300">The money you live on
        <select className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent" value={chosen} disabled={save.isPending} onChange={(e) => save.mutate(e.target.value)}>
          {Object.entries(NAMES).map(([k, name]) => <option key={k} value={k}>{name}</option>)}
        </select>
      </label>
      {chosen === 'USD' && <p className="mt-3 max-w-prose text-sm text-zinc-400">Your holdings are priced in dollars. If you spend another money, the dollar’s ups and downs are part of your result: choose it here to see how much.</p>}
      {chosen !== 'USD' && !own && <p className="mt-3 text-sm text-zinc-400">No exchange rate yet. The app tries again in a few minutes.</p>}
      {own && (
        <div className="num mt-3 max-w-prose space-y-2 text-sm text-zinc-300">
          {own.profit != null && own.return_pct != null && own.dollar_pct != null && (
            <p>Since your first trade: <b className={clsx('font-semibold', tone(own.profit))}>{signed(own.profit, inCurrency(own.profit, own.currency))}</b> ({pct(own.return_pct)}).
              Your investments made {pct(d.total_pct)} in dollars, and the dollar itself moved {pct(own.dollar_pct)} against your currency.</p>
          )}
          <p className="text-zinc-400">1 dollar = {own.rate} {own.currency}, {fmtDate(own.rate_on)}. Your broker’s rate is a little worse.</p>
          {past && (
            <p className="text-zinc-400">Since {past.since} the Core book would have made {past.own[0]}% a year counted in {chosen}, with a worst fall of {past.own[1]}%; in dollars {past.usd[0]}% and {past.usd[1]}%.
              Funds that take the dollar out (“EUR hedged”) helped a euro account until 2012 and hurt it since, so the app doesn’t recommend them.</p>
          )}
        </div>
      )}
    </Fold>
  )
}
