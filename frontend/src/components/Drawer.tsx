import { useEffect, useRef, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { X } from 'lucide-react'
import { IconButton } from './ui'

/** A panel that slides in from the right over the page (Esc or the backdrop closes it). */
export function Drawer({ open, title, sub, onClose, children, wide = false }: {
  open: boolean; title: string; sub?: ReactNode; onClose: () => void; children: ReactNode; wide?: boolean
}) {
  const panel = useRef<HTMLElement>(null)
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    panel.current?.focus()
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-40">
          <motion.div className="absolute inset-0 bg-black/60" onClick={onClose} aria-hidden
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.aside ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label={title}
            className={`absolute inset-y-0 right-0 flex w-full ${wide ? 'max-w-5xl' : 'max-w-2xl'} flex-col border-l border-zinc-800 bg-zinc-950 shadow-2xl outline-none`}
            initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ type: 'spring', stiffness: 380, damping: 40 }}>
            <header className="flex items-start justify-between gap-3 border-b border-zinc-800 px-5 py-4">
              <div>
                <h2 className="text-base font-semibold text-zinc-50">{title}</h2>
                {sub && <p className="mt-0.5 text-xs text-zinc-400">{sub}</p>}
              </div>
              <IconButton label="Close" icon={X} onClick={onClose} />
            </header>
            <div className="flex-1 overflow-y-auto px-5 py-4">{children}</div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  )
}
