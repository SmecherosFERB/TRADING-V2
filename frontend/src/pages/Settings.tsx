import { useEffect, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getSettings, putSettings } from '../lib/api'
import { useToast } from '../components/Toast'
import { Button, Card, CardHeader, Skeleton } from '../components/ui'
import { EventsCard } from '../components/EventsCard'
import { RiskProfile } from '../components/RiskProfile'

const parseList = (s: string) => [...new Set(s.split(/[\s,;]+/).map((x) => x.trim().toUpperCase()).filter(Boolean))]

function Field({ id, label, hint, children }: { id: string; label: string; hint?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="text-sm font-medium text-zinc-300">{label}</label>
      {children}
      {hint && <p className="text-xs text-zinc-500">{hint}</p>}
    </div>
  )
}

const input = 'w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-accent'

export default function Settings() {
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings })
  const qc = useQueryClient()
  const toast = useToast()
  const [capital, setCapital] = useState('')
  const [wlStocks, setWlStocks] = useState('')
  const [wlCrypto, setWlCrypto] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!settings.data) return
    setCapital(String(settings.data.capital))
    setWlStocks(settings.data.watchlist_stocks.join(', '))
    setWlCrypto(settings.data.watchlist_crypto.join(', '))
  }, [settings.data])

  const save = useMutation({
    mutationFn: putSettings,
    onSuccess: (data) => { qc.setQueryData(['settings'], data); toast('Settings saved') },
    onError: (e) => toast(`Error: ${e.message}`, 'error'),
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const c = Number(capital.replace(',', '.'))
    if (!(c > 0)) return setError('Capital must be greater than 0')
    setError(null)
    save.mutate({ capital: c, watchlist_stocks: parseList(wlStocks), watchlist_crypto: parseList(wlCrypto) })
  }

  return (
    <div className="max-w-3xl space-y-6">
      <Card>
        <CardHeader title="Capital and watchlists" sub="Your capital sizes every strategy's positions; the risk profile below sets how much each one risks." />
        {settings.isLoading ? <div className="p-4"><Skeleton className="h-40" /></div> : (
          <form onSubmit={submit} className="space-y-4 p-4">
            <Field id="capital" label="Capital" hint="All the money you put in, in USD. Added or took out some later? Enter that in My positions instead: this number follows by itself.">
              <input id="capital" inputMode="decimal" className={input} value={capital} onChange={(e) => setCapital(e.target.value)} />
            </Field>
            <Field id="wls" label="Stock watchlist" hint="Symbols always scanned in addition to the automatic universe. Comma-separated.">
              <input id="wls" className={input} value={wlStocks} onChange={(e) => setWlStocks(e.target.value)} placeholder="e.g. PLTR, ASML" />
            </Field>
            <Field id="wlc" label="Crypto watchlist">
              <input id="wlc" className={input} value={wlCrypto} onChange={(e) => setWlCrypto(e.target.value)} placeholder="e.g. SOL, PEPE" />
            </Field>
            {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
            <Button type="submit" disabled={save.isPending}>Save</Button>
          </form>
        )}
      </Card>
      <RiskProfile />
      <EventsCard />
    </div>
  )
}
