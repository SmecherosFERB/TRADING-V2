import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Briefcase } from 'lucide-react'
import { addPosition, ApiError } from '../lib/api'
import type { Signal } from '../lib/types'
import { useToast } from './Toast'
import { Button } from './ui'

const input = 'w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-emerald-500'

export function BuyForm({ signal, today }: { signal: Signal; today: string }) {
  const [open, setOpen] = useState(false)
  const [entry, setEntry] = useState(String(signal.entry))
  const [qty, setQty] = useState(String(signal.action_now?.qty || signal.qty))
  const [day, setDay] = useState(today)
  const [error, setError] = useState<string | null>(null)
  const qc = useQueryClient()
  const toast = useToast()
  const m = useMutation({
    mutationFn: (b: { signal_id: number; entry: number; qty: number; opened_at: string }) => addPosition(b),
    onSuccess: () => {
      toast('Position saved — the app will now watch it for SELL signals')
      setOpen(false)
      qc.invalidateQueries({ queryKey: ['positions'] })
      qc.invalidateQueries({ queryKey: ['signal', String(signal.id)] })
      qc.invalidateQueries({ queryKey: ['signals'] })
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : 'Could not save the position'),
  })
  if (!open) return <Button variant="secondary" size="sm" onClick={() => setOpen(true)}><Briefcase className="size-4" />{signal.direction === 'short' ? 'I shorted this' : 'I bought this'}</Button>
  const submit = (ev: FormEvent) => {
    ev.preventDefault()
    const e = Number(entry), q = Number(qty)
    if (!(e > 0) || !(q > 0)) return setError('Entry price and quantity must be above 0')
    m.mutate({ signal_id: signal.id, entry: e, qty: q, opened_at: day })
  }
  return (
    <form onSubmit={submit} noValidate className="grid w-full grid-cols-3 gap-2 rounded-xl border border-zinc-800 bg-zinc-950/60 p-3 sm:w-auto">
      <div><label htmlFor="bf-entry" className="mb-1 block text-xs text-zinc-400">Entry price</label>
        <input id="bf-entry" inputMode="decimal" className={input} value={entry} onChange={(e) => setEntry(e.target.value)} /></div>
      <div><label htmlFor="bf-qty" className="mb-1 block text-xs text-zinc-400">Quantity</label>
        <input id="bf-qty" inputMode="decimal" className={input} value={qty} onChange={(e) => setQty(e.target.value)} /></div>
      <div><label htmlFor="bf-day" className="mb-1 block text-xs text-zinc-400">Date</label>
        <input id="bf-day" type="date" className={input} value={day} onChange={(e) => setDay(e.target.value)} /></div>
      {error && <p role="alert" className="col-span-3 text-xs text-rose-400">{error}</p>}
      <div className="col-span-3 flex justify-end gap-2">
        <Button variant="ghost" size="sm" onClick={() => setOpen(false)}>Cancel</Button>
        <Button type="submit" size="sm" disabled={m.isPending}>Save position</Button>
      </div>
    </form>
  )
}
