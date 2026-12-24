import { useState, type ReactNode } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import clsx from 'clsx'
import { ChevronDown } from 'lucide-react'
import { focusRing } from './ui'

/** A closed section at the bottom of the account card. */
export function Fold({ title, note, children }: { title: string; note?: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="border-t border-zinc-800/80">
      <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)}
        className={clsx('flex w-full items-center gap-2 px-5 py-3 text-left text-sm text-zinc-300 transition-colors hover:text-zinc-50 sm:px-7', focusRing)}>
        <ChevronDown className={clsx('size-4 text-zinc-500 transition-transform', open && 'rotate-180')} />
        {title}
        {note && <span className="num ml-auto text-xs text-zinc-500">{note}</span>}
      </button>
      <AnimatePresence initial={false}>
        {open && (
          <motion.div initial={{ height: 0, opacity: 0 }} animate={{ height: 'auto', opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }} className="overflow-hidden">
            <div className="px-5 pb-5 sm:px-7">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}
