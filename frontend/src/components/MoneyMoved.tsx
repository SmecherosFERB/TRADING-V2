import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { addMoney, removeMoney } from '../lib/api'
import { fmtDate } from '../lib/format'
import { Fold } from './Fold'
import { useToast } from './Toast'
import { Button, IconButton, Segmented } from './ui'

const usd = (x: number) => `$${Math.abs(x).toLocaleString('en-US', { maximumFractionDigits: 2 })}`
const input = 'num w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent'
const localToday = () => new Date().toLocaleDateString('en-CA')

/** Money paid into the account or taken out, so that neither looks like a profit or a loss. */
export function MoneyMoved({ rows }: { rows: { id: number; on: string; amount: number }[] }) {
  const qc = useQueryClient()
  const toast = useToast()
  const [way, setWay] = useState<'in' | 'out'>('in')
  const [amount, setAmount] = useState('')
  const [on, setOn] = useState(localToday)
  const value = Number(amount.replace(/[\s,]/g, ''))
  const ok = Number.isFinite(value) && value > 0 && !!on
  const failed = (e: Error) => toast(e.message, 'error')
  const add = useMutation({
    mutationFn: () => addMoney(on, way === 'in' ? value : -value),
    onSuccess: () => {
      toast(way === 'in' ? 'Added. The next weekly check puts it to work.' : 'Recorded. The next weekly check sells what is needed.')
      setAmount('')
      void qc.invalidateQueries()
    },
    onError: failed,
  })
  const remove = useMutation({ mutationFn: (id: number) => removeMoney(id), onSuccess: () => { toast('Entry removed'); void qc.invalidateQueries() }, onError: failed })
  const submit = (e: FormEvent) => { e.preventDefault(); if (ok && !add.isPending) add.mutate() }
  const net = rows.reduce((a, r) => a + r.amount, 0)
  return (
    <Fold title="Money added or taken out" note={rows.length ? `${net < 0 ? '−' : '+'}${usd(net)}` : 'none yet'}>
      <p className="max-w-prose text-sm text-zinc-400">
        Paid more into your broker account, or took some out? Enter it here: your trades are then sized on the right amount, and it doesn’t count as a profit or a loss.
      </p>
      <form onSubmit={submit} className="mt-3 flex flex-wrap items-end gap-3">
        <Segmented value={way} onChange={setWay} options={[{ value: 'in', label: 'Added' }, { value: 'out', label: 'Taken out' }]} />
        <label className="w-32 text-xs text-zinc-400">Amount in $
          <input className={`${input} mt-1`} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="500" /></label>
        <label className="w-40 text-xs text-zinc-400">On
          <input className={`${input} mt-1`} type="date" max={localToday()} value={on} onChange={(e) => setOn(e.target.value)} /></label>
        <Button type="submit" variant="secondary" disabled={!ok || add.isPending}>{add.isPending ? 'Saving…' : 'Save'}</Button>
      </form>
      {rows.length > 0 && (
        <ul className="mt-4 divide-y divide-zinc-800/60 text-sm">
          {rows.map((r) => (
            <li key={r.id} className="num flex items-center gap-3 py-1.5">
              <span className="flex-1 text-zinc-300">{fmtDate(r.on)}</span>
              <span className="text-zinc-100">{usd(r.amount)} {r.amount > 0 ? 'added' : 'taken out'}</span>
              <IconButton label={`Remove ${usd(r.amount)} of ${fmtDate(r.on)} (entered by mistake)`} icon={Trash2} variant="danger"
                disabled={remove.isPending} onClick={() => remove.mutate(r.id)} />
            </li>
          ))}
        </ul>
      )}
    </Fold>
  )
}
