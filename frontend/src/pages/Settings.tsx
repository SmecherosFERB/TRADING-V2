import { useEffect, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getRuns, getSettings, putSettings } from '../lib/api'
import { useToast } from '../components/Toast'
import { RunsCard, SourcesCard } from '../components/SourcesCard'
import { Button, Card, CardHeader, Skeleton } from '../components/ui'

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

const input = 'w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-emerald-500'

export default function Settings() {
  const settings = useQuery({ queryKey: ['settings'], queryFn: getSettings })
  const runs = useQuery({ queryKey: ['runs'], queryFn: getRuns })
  const qc = useQueryClient()
  const toast = useToast()
  const [capital, setCapital] = useState('')
  const [risk, setRisk] = useState('')
  const [wlStocks, setWlStocks] = useState('')
  const [wlCrypto, setWlCrypto] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!settings.data) return
    setCapital(String(settings.data.capital))
    setRisk(String(settings.data.risk_pct))
    setWlStocks(settings.data.watchlist_stocks.join(', '))
    setWlCrypto(settings.data.watchlist_crypto.join(', '))
  }, [settings.data])

  const save = useMutation({
    mutationFn: putSettings,
    onSuccess: (data) => { qc.setQueryData(['settings'], data); toast('Setări salvate') },
    onError: (e) => toast(`Eroare: ${e.message}`, 'error'),
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const c = Number(capital.replace(',', '.'))
    const r = Number(risk.replace(',', '.'))
    if (!(c > 0)) return setError('Capitalul trebuie să fie mai mare decât 0')
    if (!(r > 0 && r <= 5)) return setError('Riscul trebuie să fie între 0 și 5%')
    setError(null)
    save.mutate({ capital: c, risk_pct: r, watchlist_stocks: parseList(wlStocks), watchlist_crypto: parseList(wlCrypto) })
  }

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card>
        <CardHeader title="Cont și risc" sub="Folosite pentru mărimea pozițiilor din semnalele noi." />
        {settings.isLoading ? <div className="p-4"><Skeleton className="h-40" /></div> : (
          <form onSubmit={submit} className="space-y-4 p-4">
            <Field id="capital" label="Capital" hint="În moneda contului tău (USD pentru acțiuni și crypto).">
              <input id="capital" inputMode="decimal" className={input} value={capital} onChange={(e) => setCapital(e.target.value)} />
            </Field>
            <Field id="risk" label="Risc pe trade (%)" hint="Cât pierzi dacă e atins stopul. Recomandat: 0,5–1%.">
              <input id="risk" inputMode="decimal" className={input} value={risk} onChange={(e) => setRisk(e.target.value)} />
            </Field>
            <Field id="wls" label="Watchlist acțiuni" hint="Simboluri scanate mereu, pe lângă universul automat. Separate prin virgulă.">
              <input id="wls" className={input} value={wlStocks} onChange={(e) => setWlStocks(e.target.value)} placeholder="ex: PLTR, ASML" />
            </Field>
            <Field id="wlc" label="Watchlist crypto">
              <input id="wlc" className={input} value={wlCrypto} onChange={(e) => setWlCrypto(e.target.value)} placeholder="ex: SOL, PEPE" />
            </Field>
            {error && <p role="alert" className="text-sm text-rose-400">{error}</p>}
            <Button type="submit" disabled={save.isPending}>Salvează</Button>
          </form>
        )}
      </Card>
      <div className="space-y-5">
        <SourcesCard info={runs.data} />
        <RunsCard info={runs.data} />
      </div>
    </div>
  )
}
