import { useState, type FormEvent, type ReactNode } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { getAdminSettings, getPortfolioTrades, getSettings, putAdminSettings, putSettings } from '../lib/api'
import type { AdminField } from '../lib/types'
import { useToast } from './Toast'
import { Button, Card, Segmented } from './ui'

const input = 'num w-36 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-accent'
const FEE = 'costs.per_order_usd'

function Question({ title, hint, children }: { title: string; hint: string; children: ReactNode }) {
  return (
    <fieldset className="grid gap-x-6 gap-y-2 py-3 sm:grid-cols-[1fr_auto] sm:items-center">
      <legend className="sr-only">{title}</legend>
      <div className="min-w-0"><p aria-hidden className="text-sm font-medium text-zinc-100">{title}</p><p className="max-w-prose text-xs text-zinc-400">{hint}</p></div>
      <div>{children}</div>
    </fieldset>
  )
}

/** Most people in Europe can't buy US funds, so that answer is picked for them; it is saved only with the button. */
const inEurope = () => Intl.DateTimeFormat().resolvedOptions().timeZone.startsWith('Europe/')

function Form({ capital, fields }: { capital: number; fields: AdminField[] }) {
  const field = (key: string) => fields.find((f) => f.key === key)
  const funds = field('account.funds')
  const [money, setMoney] = useState(String(capital))
  const [broker, setBroker] = useState<'us' | 'european'>(funds && !funds.overridden && inEurope() ? 'european' : (funds?.value as 'us' | 'european') ?? 'us')
  const [whole, setWhole] = useState<'parts' | 'whole'>(field('account.whole_shares')?.value ? 'whole' : 'parts')
  const [fee, setFee] = useState(String(field(FEE)?.value ?? 0))
  const [currency, setCurrency] = useState(String(field('account.currency')?.value ?? 'USD'))
  const [error, setError] = useState<string | null>(null)
  const qc = useQueryClient()
  const toast = useToast()
  const save = useMutation({
    mutationFn: async (x: { capital: number; fee: number }) => {
      await putAdminSettings({ 'account.funds': broker, 'account.whole_shares': whole === 'whole', [FEE]: x.fee, 'account.currency': currency })
      await putSettings({ capital: x.capital, setup_done: true })         // last: a refused answer keeps the card open
    },
    onSuccess: () => { qc.invalidateQueries(); toast('Saved. Your trades are worked out for this account') },
    onError: (e) => setError(e.message),
  })
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const c = Number(money.replace(/[\s$]/g, '').replace(',', '.')), f = Number((fee || '0').replace(/[\s$]/g, '').replace(',', '.'))
    if (!(c > 0)) return setError('Enter how much money the plan should use, in dollars, above 0')
    if (!(f >= 0)) return setError('Enter the fee in dollars, or 0')
    setError(null)
    save.mutate({ capital: c, fee: f })
  }
  return (
    <form onSubmit={submit} className="mt-2">
      <div className="divide-y divide-zinc-800/80">
        <Question title="Money for the plan, in US dollars" hint="Everything you want the app to plan with. Leave out what you may need within a few years: the plan has fallen by a fifth before.">
          <input aria-label="Money for the plan, in US dollars" inputMode="decimal" className={input} value={money} onChange={(e) => setMoney(e.target.value)} />
        </Question>
        <Question title="Where is your broker?" hint="Brokers in the EU and the UK can’t sell you the US funds. The list then names the European ones.">
          <Segmented value={broker} onChange={setBroker} options={[{ value: 'european', label: 'EU or UK' }, { value: 'us', label: 'US or elsewhere' }]} />
        </Question>
        <Question title="Does it sell parts of a share?" hint="If not, the list asks for whole shares and puts what is left in T-bills.">
          <Segmented value={whole} onChange={setWhole} options={[{ value: 'parts', label: 'Yes' }, { value: 'whole', label: 'Whole shares only' }]} />
        </Question>
        <Question title="Smallest fee per order, in dollars" hint="0 if there is none. In a small account, fees can cost more than the plan earns.">
          <input aria-label="Smallest fee per order, in dollars" inputMode="decimal" className={input} value={fee} onChange={(e) => setFee(e.target.value)} />
        </Question>
        <Question title="Your currency" hint="My positions then also shows the account in it. Prices and trades stay in dollars.">
          <select aria-label="Your currency" className={input} value={currency} onChange={(e) => setCurrency(e.target.value)}>
            {(field('account.currency')?.choices ?? ['USD']).map((c) => <option key={c}>{c}</option>)}
          </select>
        </Question>
      </div>
      {error && <p role="alert" className="pb-2 text-sm text-rose-300">{error}</p>}
      <div className="flex flex-wrap items-center gap-3 border-t border-zinc-800/80 pt-3">
        <Button type="submit" disabled={save.isPending}>Save my answers</Button>
        <p className="text-xs text-zinc-500">You can change them later under <Link to="/admin?tab=account" className="text-accent underline-offset-2 hover:underline">Admin</Link>.</p>
      </div>
    </form>
  )
}

/** What the first list of trades depends on, asked before anyone places it. Gone once it is answered or trades are confirmed. */
export function SetupCard() {
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings })
  const trades = useQuery({ queryKey: ['portfolio-trades'], queryFn: getPortfolioTrades })
  const open = settings.data && !settings.data.setup_done && trades.data && !trades.data.holdings.length
  const fields = useQuery({ queryKey: ['admin-settings'], queryFn: getAdminSettings, enabled: Boolean(open) })
  if (!open || !fields.data) return null
  return (
    <Card className="p-4 sm:p-6">
      <section aria-label="Your account" className="max-w-3xl">
        <h2 className="text-lg font-semibold text-zinc-100">Five questions before your first trades</h2>
        <p className="text-sm text-zinc-300">The list of trades is worked out from these answers.</p>
        <Form capital={settings.data.capital} fields={fields.data} />
      </section>
    </Card>
  )
}
