import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarPlus, Trash2 } from 'lucide-react'
import { addEvent, ApiError, deleteEvent, getEvents } from '../lib/api'
import type { CatalystEventIn, EventKind, Market } from '../lib/types'
import { fmtDate } from '../lib/format'
import { MARKET_LABEL } from '../lib/labels'
import { useToast } from './Toast'
import { Badge, Button, Card, CardHeader, Skeleton } from './ui'

const KINDS: EventKind[] = ['clinical', 'conference', 'regulatory', 'other']
const input = 'w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-emerald-500'
const label = 'mb-1 block text-xs text-zinc-400'
// Same calendar day the server uses for "upcoming" (New York), as YYYY-MM-DD.
const todayNY = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'America/New_York' }).format(new Date())

/** Catalyst calendar. With `symbol`/`market` it shows and adds events for that symbol only (Signal page);
 * without them it lists every upcoming event and the form asks for the symbol (Settings page). */
export function EventsCard({ symbol, market }: { symbol?: string; market?: Market }) {
  const scoped = Boolean(symbol && market)
  const qc = useQueryClient()
  const toast = useToast()
  const key = ['events', symbol ?? '*', market ?? '*']
  const q = useQuery({ queryKey: key, queryFn: () => getEvents({ symbol, market, upcoming: true }) })
  const [sym, setSym] = useState('')
  const [mkt, setMkt] = useState<Market>('stocks')
  const [day, setDay] = useState('')
  const [kind, setKind] = useState<EventKind>('other')
  const [note, setNote] = useState('')
  const [block, setBlock] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const refresh = () => qc.invalidateQueries({ queryKey: ['events'] })
  const add = useMutation({
    mutationFn: (e: CatalystEventIn) => addEvent(e),
    onSuccess: () => { setNote(''); setDay(''); setError(null); toast('Event added'); refresh() },
    onError: (e) => setError(e instanceof ApiError ? e.message : 'Could not add the event'),
  })
  const del = useMutation({
    mutationFn: (id: number) => deleteEvent(id),
    onSuccess: refresh,
    onError: (e) => toast(`Could not delete the event: ${e.message}`, 'error'),
  })

  function submit(ev: FormEvent) {
    ev.preventDefault()
    const s = scoped ? symbol! : sym.trim().toUpperCase()
    if (!s) return setError('Symbol is required')
    if (!day) return setError('Date is required')
    if (day < todayNY()) return setError('That date is in the past — only upcoming events are listed and can block signals')
    if (!note.trim()) return setError('Note is required')
    add.mutate({ market: scoped ? market! : mkt, symbol: s, day, kind, note: note.trim(), block })
  }

  return (
    <Card>
      <CardHeader title="Catalyst calendar"
        sub={scoped ? 'Your events for this symbol' : 'Clinical readouts, conferences, regulatory dates. A blocking event vetoes new signals within the veto window (Admin → Settings).'} />
      <div className="space-y-3 p-4 text-sm">
        {q.isPending && <Skeleton className="h-10" />}
        {q.isError && <p className="text-zinc-500">Could not load events</p>}
        {q.data && q.data.length === 0 && <p className="text-zinc-500">No upcoming events</p>}
        {q.data && q.data.length > 0 && (
          <ul className="space-y-2">
            {q.data.map((e) => (
              <li key={e.id} className="flex items-center gap-2">
                <span className="w-24 shrink-0 text-xs text-zinc-400">{fmtDate(e.day)}</span>
                {!scoped && <span className="font-medium text-zinc-200">{e.symbol}<span className="ml-1 text-xs text-zinc-500">{MARKET_LABEL[e.market]}</span></span>}
                <span className="min-w-0 flex-1 truncate text-zinc-300" title={e.note}><span className="text-zinc-500">{e.kind} · </span>{e.note}</span>
                {e.block ? <Badge tone="red">Blocks</Badge> : <Badge>Info</Badge>}
                <button type="button" aria-label={`Delete ${e.note}`} onClick={() => del.mutate(e.id)}
                  className="rounded p-1 text-zinc-500 hover:bg-zinc-800 hover:text-rose-300"><Trash2 className="size-4" /></button>
              </li>
            ))}
          </ul>
        )}
        <form onSubmit={submit} noValidate className="grid grid-cols-2 gap-2 border-t border-zinc-800 pt-3">
          {!scoped && (
            <>
              <div><label htmlFor="ev-sym" className={label}>Symbol</label>
                <input id="ev-sym" className={input} value={sym} onChange={(e) => setSym(e.target.value)} placeholder="e.g. ABSI" /></div>
              <div><label htmlFor="ev-mkt" className={label}>Market</label>
                <select id="ev-mkt" className={input} value={mkt} onChange={(e) => setMkt(e.target.value as Market)}>
                  <option value="stocks">{MARKET_LABEL.stocks}</option><option value="crypto">{MARKET_LABEL.crypto}</option>
                </select></div>
            </>
          )}
          <div><label htmlFor={`ev-day-${symbol ?? 'all'}`} className={label}>Date</label>
            <input id={`ev-day-${symbol ?? 'all'}`} type="date" className={input} value={day} onChange={(e) => setDay(e.target.value)} /></div>
          <div><label htmlFor={`ev-kind-${symbol ?? 'all'}`} className={label}>Kind</label>
            <select id={`ev-kind-${symbol ?? 'all'}`} className={input} value={kind} onChange={(e) => setKind(e.target.value as EventKind)}>
              {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
            </select></div>
          <div className="col-span-2"><label htmlFor={`ev-note-${symbol ?? 'all'}`} className={label}>Note</label>
            <input id={`ev-note-${symbol ?? 'all'}`} maxLength={200} className={input} value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Phase 1 data at ASH" /></div>
          <label className="col-span-2 flex items-center gap-2 text-xs text-zinc-400">
            <input type="checkbox" checked={block} onChange={(e) => setBlock(e.target.checked)} className="accent-emerald-500" />
            Block signals
          </label>
          {error && <p role="alert" className="col-span-2 text-xs text-rose-400">{error}</p>}
          <Button type="submit" disabled={add.isPending} className="col-span-2 inline-flex items-center justify-center gap-2">
            <CalendarPlus className="size-4" />Add event
          </Button>
        </form>
      </div>
    </Card>
  )
}
