import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { getAccess, setPassword } from '../../lib/api'
import { useToast } from '../Toast'
import { Button, Card, CardHeader } from '../ui'

const input = 'mt-1 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1.5 text-sm text-zinc-100 outline-none focus:border-accent'
const SHORTEST = 8

/** An optional password for the whole app: useful when others share the network, or the app is reachable from outside. */
export function PasswordCard() {
  const qc = useQueryClient()
  const toast = useToast()
  const on = useQuery({ queryKey: ['access'], queryFn: getAccess }).data?.password
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [again, setAgain] = useState('')
  const save = useMutation({
    mutationFn: (word: string) => setPassword({ new: word, current }),
    onSuccess: (r) => {
      toast(r.password ? 'Password saved. Every other device has to log in again.' : 'The app has no password any more')
      setCurrent(''); setNext(''); setAgain('')
      void qc.invalidateQueries({ queryKey: ['access'] })
    },
    onError: (e) => toast(e.message, 'error'),
  })
  const differ = again !== '' && again !== next
  const ok = next.length >= SHORTEST && next === again && (!on || current !== '')
  const submit = (e: FormEvent) => { e.preventDefault(); if (ok && !save.isPending) save.mutate(next) }
  if (on === undefined) return null
  return (
    <Card>
      <CardHeader title="Password" sub={on ? 'Every page asks for it once per device, for 90 days.'
        : 'None now: anyone on your network can open the app and change it. Set one if others share your network, or if the app is reachable from outside.'} />
      <form onSubmit={submit} className="grid grid-cols-1 gap-3 p-4 sm:grid-cols-3">
        {/* the browser's password manager needs a name next to it */}
        <input type="text" name="username" autoComplete="username" value="TRADING-V2" readOnly hidden />
        {on && <label className="text-xs text-zinc-400 sm:max-w-xs">Present password
          <input className={input} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} /></label>}
        <label className="text-xs text-zinc-400 sm:max-w-xs">New password, at least {SHORTEST} characters
          <input className={input} type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} /></label>
        <label className="text-xs text-zinc-400 sm:max-w-xs">The new one again
          <input className={input} type="password" autoComplete="new-password" value={again} aria-invalid={differ} onChange={(e) => setAgain(e.target.value)} />
          {differ && <span className="mt-1 block text-rose-400">The two are different</span>}</label>
        <div className="flex flex-wrap gap-2 sm:col-span-3">
          <Button type="submit" variant="secondary" disabled={!ok || save.isPending}>{on ? 'Change the password' : 'Set the password'}</Button>
          {on && <Button variant="ghost" disabled={!current || save.isPending} onClick={() => save.mutate('')}>Remove it</Button>}
        </div>
      </form>
    </Card>
  )
}
