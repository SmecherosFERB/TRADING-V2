import { useEffect, useId, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { Search } from 'lucide-react'
import { findSymbols } from '../lib/api'
import type { Market, SymbolHit } from '../lib/types'
import { Button } from './ui'

const looksLikeSymbol = (t: string) => /^[A-Z0-9.-]{1,15}$/i.test(t)

/** A symbol or a company's name, with suggestions. Arrow keys choose, Enter opens. */
export function SymbolSearch({ value, onPick, autoFocus }: { value: string; onPick: (symbol: string, market: Market) => void; autoFocus?: boolean }) {
  const id = useId()
  const [text, setText] = useState(value)
  const [shownFor, setShownFor] = useState(value)
  if (shownFor !== value) { setShownFor(value); setText(value) }        // the address changed (Back, a link)
  const [asked, setAsked] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  const typed = text.trim()
  useEffect(() => {
    const t = setTimeout(() => setAsked(typed), 200)
    return () => clearTimeout(t)
  }, [typed])
  const q = useQuery({ queryKey: ['symbols', asked.toLowerCase()], queryFn: () => findSymbols(asked), enabled: open && asked.length > 0, staleTime: 3_600_000, retry: false })
  const hits = open && typed && asked === typed ? q.data ?? [] : []
  const pick = (h: SymbolHit) => { setOpen(false); setActive(-1); setText(h.symbol); onPick(h.symbol, h.market) }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!typed) return
    if (active >= 0 && hits[active]) return pick(hits[active])
    const found = asked === typed && q.data ? q.data : await findSymbols(typed).catch(() => [] as SymbolHit[])
    const best = found.find((h) => h.symbol === typed.toUpperCase()) ?? (looksLikeSymbol(typed) && !found.length ? null : found[0])
    if (best) pick(best)
    else if (looksLikeSymbol(typed)) { setOpen(false); onPick(typed.toUpperCase(), 'stocks') }
  }
  const keys = (e: KeyboardEvent) => {
    if (e.key === 'Escape') { setOpen(false); setActive(-1) }
    if (!hits.length || (e.key !== 'ArrowDown' && e.key !== 'ArrowUp')) return
    e.preventDefault()
    setActive((a) => (e.key === 'ArrowDown' ? (a + 1) % hits.length : (a <= 0 ? hits.length : a) - 1))
  }
  return (
    <form onSubmit={submit} role="search" className="flex w-full max-w-2xl gap-2">
      <div className="relative min-w-0 flex-1">
        <Search aria-hidden className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-zinc-500" />
        <input role="combobox" aria-label="Stock, fund or coin" aria-expanded={hits.length > 0} aria-controls={`${id}-list`} aria-autocomplete="list"
          aria-activedescendant={active >= 0 && hits[active] ? `${id}-${active}` : undefined} autoFocus={autoFocus} autoComplete="off" autoCapitalize="off" spellCheck={false}
          value={text} placeholder="Name or symbol: Apple, NVDA, Solana" onKeyDown={keys}
          onFocus={(e) => e.target.select()} onBlur={() => setOpen(false)}
          onChange={(e) => { setText(e.target.value); setOpen(true); setActive(-1) }}
          className="w-full rounded-lg border border-zinc-700 bg-zinc-950 py-2.5 pl-9 pr-3 text-base text-zinc-100 outline-none placeholder:text-zinc-500 focus:border-accent sm:text-sm" />
        {hits.length > 0 && (
          <ul id={`${id}-list`} role="listbox" aria-label="Suggestions"
            className="absolute inset-x-0 top-full z-20 mt-1.5 max-h-80 overflow-y-auto rounded-xl border border-zinc-700 bg-zinc-900 py-1 shadow-2xl">
            {hits.map((h, i) => (
              <li key={`${h.market}-${h.symbol}`} id={`${id}-${i}`} role="option" aria-selected={i === active}
                onMouseDown={(e) => { e.preventDefault(); pick(h) }} onMouseEnter={() => setActive(i)}
                className={clsx('flex cursor-pointer items-baseline gap-3 px-3 py-2 text-sm', i === active && 'bg-zinc-800')}>
                <span className="w-20 shrink-0 font-semibold text-zinc-100">{h.symbol}</span>
                <span className="min-w-0 flex-1 truncate text-zinc-300">{h.name}</span>
                <span className="shrink-0 text-xs text-zinc-500">{h.where ? `${h.kind}, ${h.where}` : h.kind}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      <Button type="submit" className="h-auto!">Look up</Button>
    </form>
  )
}
