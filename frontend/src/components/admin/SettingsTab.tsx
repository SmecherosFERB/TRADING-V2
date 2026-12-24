import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, RotateCcw } from 'lucide-react'
import clsx from 'clsx'
import { ApiError, getAdminSettings, putAdminSettings, resetAdminSetting, resetAllAdminSettings } from '../../lib/api'
import type { AdminField } from '../../lib/types'
import { useToast } from '../Toast'
import { Badge, Button, Card, CardHeader, IconButton, Skeleton, ToggleChip, focusRing } from '../ui'

type Draft = Record<string, string | boolean>
const toDraft = (fields: AdminField[]): Draft =>
  Object.fromEntries(fields.map((f) => [f.key, f.type === 'bool' ? Boolean(f.value) : String(f.value)]))
const input = 'w-40 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent'

/** One line under each settings group, so it's clear what each part changes. */
const GROUP_HELP: Record<string, string> = {
  General: 'When the daily runs happen and which stocks and coins are scanned.',
  'Signals: scoring & history': 'How signals are scored and how their historical odds are measured.',
  'Trade plan': 'Stop distance and position caps that every signal strategy uses.',
  Costs: 'Commissions and slippage used in every simulated trade and backtest.',
  'Data quality': 'When price data counts as broken or stale.',
  'News & sentiment': 'Which news vetoes a signal and when sentiment counts as crowded.',
  Integrations: 'Alpaca paper trading, Reddit news and the separate Crypto Pro app.',
}

/** General settings (folding groups), only some groups (`only`, e.g. the integrations on Connections), or — with
 *  `strategy` — that strategy's own fields for its drawer. */
export function SettingsTab({ strategy, only, exclude }: { strategy?: string; only?: string[]; exclude?: string[] } = {}) {
  const qc = useQueryClient()
  const toast = useToast()
  const q = useQuery({ queryKey: ['admin-settings'], queryFn: getAdminSettings })
  const [draft, setDraft] = useState<Draft>({})
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [query, setQuery] = useState('')
  const [changedOnly, setChangedOnly] = useState(false)
  const [openGroups, setOpenGroups] = useState<Set<string>>(new Set())
  // the group lists arrive as new arrays on every render: compare them by content
  const onlyKey = only?.join('|') ?? null, excludeKey = (exclude ?? []).join('|')
  const inScope = useCallback((f: AdminField) => (strategy ? f.strategy === strategy : !f.strategy)
    && (onlyKey == null || onlyKey.split('|').includes(f.group)) && !(excludeKey ? excludeKey.split('|') : []).includes(f.group),
  [strategy, onlyKey, excludeKey])
  const folding = !strategy && onlyKey == null
  useEffect(() => { if (q.data) setDraft(toDraft(q.data)) }, [q.data])
  const visible = useMemo(() => {
    const words = query.toLowerCase().split(/\s+/).filter(Boolean)
    return (q.data ?? []).filter((f) => inScope(f) && (!changedOnly || f.overridden)
      && words.every((w) => `${f.label} ${f.help} ${f.group} ${f.key}`.toLowerCase().includes(w)))
  }, [q.data, query, changedOnly, inScope])
  const own = useMemo(() => (q.data ?? []).filter(inScope), [q.data, inScope])
  const groups = useMemo(() => {
    const g: Record<string, AdminField[]> = {}
    for (const f of visible) (g[(!folding && f.section) || f.group] ??= []).push(f)
    return g
  }, [visible, folding])

  const onSaved = (data: AdminField[], msg: string) => {
    qc.setQueryData(['admin-settings'], data)
    qc.invalidateQueries({ queryKey: ['pro-enabled'] })  // the Crypto Pro switch shows or hides its menu at once
    setErrors({})
    toast(msg)
  }
  const save = useMutation({
    mutationFn: (patch: Record<string, unknown>) => putAdminSettings(patch),
    onSuccess: (d) => onSaved(d, 'Settings saved'),
    onError: (e) => {
      const errs = e instanceof ApiError ? (e.detail as { errors?: Record<string, string> } | undefined)?.errors : undefined
      if (errs) setErrors(errs)
      else toast(`Error: ${e.message}`, 'error')
    },
  })
  const reset = useMutation({ mutationFn: (key: string) => resetAdminSetting(key), onSuccess: (d) => onSaved(d, 'Reset to default') })
  const resetAll = useMutation({ mutationFn: () => resetAllAdminSettings(), onSuccess: (d) => onSaved(d, 'All settings reset') })
  const resetStrategy = useMutation({  // only this strategy's own fields
    mutationFn: async () => {
      let last: AdminField[] | undefined
      for (const f of own.filter((x) => x.overridden)) last = await resetAdminSetting(f.key)
      return last ?? (q.data ?? [])
    },
    onSuccess: (d) => onSaved(d, 'Strategy reset to its defaults'),
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const patch: Record<string, unknown> = {}
    for (const f of own) {
      const v = draft[f.key]
      const original = f.type === 'bool' ? Boolean(f.value) : String(f.value)
      if (v === original) continue
      patch[f.key] = f.type === 'bool' || f.type === 'time' || f.type === 'choice' || f.type === 'text' || String(v).trim() === '' ? v : Number(v)
    }
    if (Object.keys(patch).length === 0) return toast('Nothing changed')
    save.mutate(patch)
  }

  if (q.isLoading || !q.data) return <Skeleton className="h-96" />
  return (
    <form onSubmit={submit} noValidate className="space-y-5">
      {folding && <div className="flex flex-wrap items-center gap-2">
        <input type="search" aria-label="Search settings" placeholder="Search settings, e.g. exit, crypto, news"
          value={query} onChange={(e) => setQuery(e.target.value)}
          className="w-full max-w-sm rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 outline-none focus:border-accent" />
        <ToggleChip pressed={changedOnly} onClick={() => setChangedOnly((x) => !x)} count={own.filter((f) => f.overridden).length}>Changed only</ToggleChip>
        <span className="text-xs text-zinc-500">{visible.length} of {own.length} settings</span>
      </div>}
      {visible.length === 0 && <Card className="p-6 text-center text-sm text-zinc-400">No setting matches. Clear the search or the filter.</Card>}
      {Object.entries(groups).map(([group, fields]) => {
        const expanded = !folding || openGroups.has(group) || query.trim() !== '' || changedOnly
        const changed = fields.filter((f) => f.overridden).length
        return (
        <Card key={group}>
          {folding ? (
            <button type="button" aria-expanded={expanded}
              onClick={() => setOpenGroups((g) => { const n = new Set(g); if (n.has(group)) n.delete(group); else n.add(group); return n })}
              className={clsx('flex w-full items-center gap-3 rounded-[14px] px-4 py-3.5 text-left transition-colors hover:bg-zinc-800/30', focusRing)}>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-zinc-100">{group}</h3>
                  {changed > 0 && <Badge tone="amber">{changed} changed</Badge>}
                </div>
                {GROUP_HELP[group] && <p className="mt-0.5 text-xs text-zinc-400">{GROUP_HELP[group]}</p>}
              </div>
              <span className="text-xs text-zinc-500">{fields.length}</span>
              <ChevronDown className={clsx('size-4 text-zinc-500 transition-transform', expanded && 'rotate-180')} />
            </button>
          ) : <CardHeader title={group} sub={strategy || only ? undefined : GROUP_HELP[group]} />}
          {expanded && (
          <div className={clsx('divide-y divide-zinc-800/70', folding && 'border-t border-zinc-800/80')}>
            {fields.map((f) => (
              <div key={f.key} className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <label htmlFor={f.key} className="text-sm font-medium text-zinc-200">{f.label}</label>
                  <p className="text-xs text-zinc-500">{f.help} <span className="text-zinc-600">Default: {String(f.default)}{f.unit && f.type !== 'bool' ? ` ${f.unit}` : ''}</span></p>
                  {errors[f.key] && <p role="alert" className="mt-1 text-xs text-rose-400">{errors[f.key]}</p>}
                </div>
                <div className="flex items-center gap-2">
                  {f.type === 'bool' ? (
                    <input id={f.key} type="checkbox" checked={Boolean(draft[f.key])} className="size-5 accent-[var(--color-accent)]"
                      onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.checked }))} />
                  ) : f.type === 'choice' ? (
                    <select id={f.key} className={clsx(input, errors[f.key] && 'border-rose-500')} value={String(draft[f.key] ?? '')}
                      onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))}>
                      {(f.choices ?? []).map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  ) : (
                    <input id={f.key} className={clsx(input, errors[f.key] && 'border-rose-500')}
                      type={f.secret ? 'password' : f.type === 'time' ? 'time' : f.type === 'text' ? 'text' : 'number'} step={f.type === 'int' ? 1 : 'any'}
                      min={f.min ?? undefined} max={f.max ?? undefined} value={String(draft[f.key] ?? '')}
                      onChange={(e) => setDraft((d) => ({ ...d, [f.key]: e.target.value }))} />
                  )}
                  <span className="w-16 whitespace-nowrap text-xs text-zinc-500">{f.type !== 'bool' ? f.unit : ''}</span>
                  <IconButton label={`Reset ${f.label} to default`} icon={RotateCcw} disabled={!f.overridden}
                    onClick={() => reset.mutate(f.key)} className="disabled:invisible" />
                </div>
              </div>
            ))}
          </div>
          )}
        </Card>
        )
      })}
      <div className="sticky bottom-24 z-10 lg:bottom-4 ml-auto flex w-fit items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/95 p-2 shadow-xl backdrop-blur">
        {strategy
          ? <Button type="button" variant="ghost" disabled={!own.some((f) => f.overridden)} onClick={() => window.confirm('Reset this strategy’s settings to their defaults?') && resetStrategy.mutate()}>Reset to defaults</Button>
          : folding ? <Button type="button" variant="ghost" onClick={() => window.confirm('Reset all general settings to defaults? (Strategy settings keep their values.)') && resetAll.mutate()}>Reset all</Button> : null}
        <Button type="submit" disabled={save.isPending}>Save</Button>
      </div>
    </form>
  )
}
