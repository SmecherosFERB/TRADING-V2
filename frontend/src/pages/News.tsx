import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { useQuery } from '@tanstack/react-query'
import clsx from 'clsx'
import { motion } from 'motion/react'
import { ExternalLink, Search } from 'lucide-react'
import { getNewsCheck } from '../lib/api'
import type { FeedItem, FeedPlatform, Market } from '../lib/types'
import { MARKET_LABEL } from '../lib/labels'
import { Badge, Button, Card, CardHeader, EmptyState, Segmented, Skeleton, ToggleChip } from '../components/ui'

const WINDOWS = [{ hours: 24, label: '24h' }, { hours: 48, label: '48h' }, { hours: 72, label: '72h' }, { hours: 168, label: '1 week' }]
const PLATFORM: Record<FeedPlatform, { label: string; tone: 'blue' | 'amber' | 'green' | 'neutral' }> = {
  news: { label: 'News', tone: 'blue' }, reddit: { label: 'Reddit', tone: 'amber' },
  stocktwits: { label: 'StockTwits', tone: 'green' }, hn: { label: 'Hacker News', tone: 'neutral' },
}
const VETO = new Set(['dilution', 'investigation', 'hack', 'delisting'])
const PAGE = 60
const input = 'rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-accent'

function minutesSince(iso: string) {
  return Math.max(0, Math.round((Date.now() - Date.parse(iso)) / 60000))
}

function ago(iso: string) {
  const m = (Date.now() - Date.parse(iso)) / 60000
  if (m < 60) return `${Math.max(1, Math.round(m))}m ago`
  if (m < 1440) return `${Math.round(m / 60)}h ago`
  return `${Math.round(m / 1440)}d ago`
}

function Row({ it, i }: { it: FeedItem; i: number }) {
  const p = PLATFORM[it.platform]
  const showText = it.text && !it.text.startsWith(it.title.replace(/…$/, ''))
  return (
    <motion.li initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}
      transition={{ delay: Math.min(i, 15) * 0.03, duration: 0.25, ease: 'easeOut' }} className="space-y-1 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
        <Badge tone={p.tone}>{p.label}</Badge>
        <span className="text-zinc-300">{it.source}</span>
        {it.author && <span>· {it.author}</span>}
        <span>· {ago(it.published)}</span>
        {it.also_in.length > 0 && <span className="text-zinc-500">· also in {it.also_in.join(', ')}</span>}
      </div>
      <a href={it.url} target="_blank" rel="noreferrer" className="group inline-flex items-start gap-1 font-medium text-zinc-100 hover:text-accent">
        {it.title}<ExternalLink aria-hidden className="mt-1 size-3 shrink-0 opacity-0 transition group-hover:opacity-70" />
      </a>
      {showText && <p className="text-sm text-zinc-400">{it.text}</p>}
      {it.tags.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {it.tags.map((t) => <Badge key={t} tone={VETO.has(t) ? 'red' : 'neutral'}>{t}</Badge>)}
        </div>
      )}
    </motion.li>
  )
}

export default function News() {
  const [params, setParams] = useSearchParams()
  const symbol = (params.get('symbol') || '').toUpperCase()
  const market: Market = params.get('market') === 'crypto' ? 'crypto' : 'stocks'
  const asked = Number(params.get('hours'))
  const hours = WINDOWS.some((w) => w.hours === asked) ? asked : 24  // a hand-edited link can't break the page
  const [draft, setDraft] = useState(symbol)
  const [draftMarket, setDraftMarket] = useState<Market>(market)
  const [platform, setPlatform] = useState<FeedPlatform | 'all'>('all')
  const [all, setAll] = useState(false)
  const [urlKey, setUrlKey] = useState(`${symbol}|${market}`)
  if (urlKey !== `${symbol}|${market}`) {  // the URL changed (Back / Forward): show it in the inputs
    setUrlKey(`${symbol}|${market}`); setDraft(symbol); setDraftMarket(market)
  }
  const q = useQuery({ queryKey: ['news-check', market, symbol, hours], queryFn: () => getNewsCheck(market, symbol, hours),
    enabled: Boolean(symbol), staleTime: 600_000 })
  const go = (next: Record<string, string>) => { setAll(false); setPlatform('all'); setParams({ symbol, market, hours: String(hours), ...next }) }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    const s = draft.trim().toUpperCase()
    if (s) { setPlatform('all'); go({ symbol: s, market: draftMarket }) }
  }
  const items = q.data?.items ?? []
  const counts = items.reduce<Record<string, number>>((c, i) => ({ ...c, [i.platform]: (c[i.platform] ?? 0) + 1 }), {})
  const shown = platform === 'all' ? items : items.filter((i) => i.platform === platform)
  const down = (q.data?.sources ?? []).filter((s) => s.status !== 'ok')
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-zinc-50">News check</h1>
        <p className="text-sm text-zinc-400">What news sites, Reddit, StockTwits and Hacker News say about a stock or coin — newest first.</p>
      </div>
      <Card className="p-4">
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <div>
            <label htmlFor="news-symbol" className="mb-1 block text-xs text-zinc-400">Symbol</label>
            <input id="news-symbol" className={clsx(input, 'w-32 uppercase placeholder:normal-case')} value={draft} onChange={(e) => setDraft(e.target.value)} placeholder="e.g. NVDA" />
          </div>
          <Segmented value={draftMarket} onChange={setDraftMarket}
            options={[{ value: 'stocks', label: MARKET_LABEL.stocks }, { value: 'crypto', label: MARKET_LABEL.crypto }]} />
          <Button type="submit"><Search className="size-4" />Check news</Button>
          <div role="group" aria-label="Time window" className="ml-auto flex flex-wrap gap-1.5">
            {WINDOWS.map((w) => (
              <ToggleChip key={w.hours} pressed={hours === w.hours} onClick={() => go({ hours: String(w.hours) })}>{w.label}</ToggleChip>
            ))}
          </div>
        </form>
      </Card>
      {!symbol ? (
        <Card><EmptyState title="Enter a stock or coin">Type a symbol (e.g. NVDA, ABSI, SOL), choose the market and press Check news.</EmptyState></Card>
      ) : q.isPending ? <Skeleton className="h-64" /> : q.isError ? (
        <Card><EmptyState title="Could not load news">{(q.error as Error).message}</EmptyState></Card>
      ) : (
        <Card>
          <CardHeader
            title={`${q.data.symbol}${q.data.name ? ` — ${q.data.name}` : ''} · ${items.length} results · last ${WINDOWS.find((w) => w.hours === hours)?.label ?? `${hours}h`}`}
            sub={<>
              {q.data.sources.filter((s) => s.status === 'ok').map((s) => `${s.name} ${s.count}`).join(' · ')}
              {down.length > 0 && <span className="text-amber-300"> · {down.map((s) => `${s.name}: unavailable`).join(' · ')}</span>}
              {q.data.cached && <span className="text-zinc-500"> · cached {minutesSince(q.data.fetched_at)} min ago (refreshes after 10 minutes)</span>}
            </>}
            right={
              <div role="group" aria-label="Filter by platform" className="flex flex-wrap gap-1.5">
                <ToggleChip pressed={platform === 'all'} onClick={() => setPlatform('all')} count={items.length}>All</ToggleChip>
                {(Object.keys(PLATFORM) as FeedPlatform[]).filter((p) => counts[p]).map((p) => (
                  <ToggleChip key={p} pressed={platform === p} onClick={() => setPlatform(p)} count={counts[p]}>{PLATFORM[p].label}</ToggleChip>
                ))}
              </div>
            } />
          {!shown.length ? <EmptyState title="Nothing in this window">Try a longer window — or this stock is simply quiet.</EmptyState> : (
            <ul key={`${symbol}-${hours}-${platform}`} className="divide-y divide-zinc-800/70">
              {(all ? shown : shown.slice(0, PAGE)).map((it, k) => <Row key={`${it.url}-${k}`} it={it} i={k} />)}
            </ul>
          )}
          {!all && shown.length > PAGE && (
            <div className="border-t border-zinc-800/80 p-3 text-center"><Button variant="ghost" size="sm" onClick={() => setAll(true)}>Show all {shown.length}</Button></div>
          )}
        </Card>
      )}
    </div>
  )
}
