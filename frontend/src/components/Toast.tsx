import { createContext, useCallback, useContext, useState, type ReactNode } from 'react'
import clsx from 'clsx'

type Toast = { id: number; text: string; tone: 'ok' | 'error' }
const Ctx = createContext<(text: string, tone?: 'ok' | 'error') => void>(() => {})

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((text: string, tone: 'ok' | 'error' = 'ok') => {
    const id = Date.now() + Math.random()
    setItems((x) => [...x, { id, text, tone }])
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4000)
  }, [])
  return (
    <Ctx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-20 right-4 z-50 sm:bottom-4 flex flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} role="status"
            className={clsx('rounded-lg px-4 py-2 text-sm shadow-lg ring-1',
              t.tone === 'ok' ? 'bg-zinc-800 text-zinc-100 ring-zinc-700' : 'bg-rose-950 text-rose-200 ring-rose-800')}>
            {t.text}
          </div>
        ))}
      </div>
    </Ctx.Provider>
  )
}

export const useToast = () => useContext(Ctx)
