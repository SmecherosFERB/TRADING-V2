import { useQuery } from '@tanstack/react-query'
import { motion } from 'motion/react'
import { getBars } from '../lib/api'

export function Sparkline({ id, width = 96, height = 28 }: { id: number; width?: number; height?: number }) {
  const { data } = useQuery({ queryKey: ['bars', id, 60], queryFn: () => getBars(id, 60), staleTime: 5 * 60_000 })
  if (!data || data.length < 2) return <div style={{ width, height }} />
  const closes = data.map((b) => b.close)
  const min = Math.min(...closes)
  const max = Math.max(...closes)
  const pts = closes
    .map((c, i) => `${(i / (closes.length - 1)) * width},${height - ((c - min) / (max - min || 1)) * (height - 2) - 1}`)
    .join(' ')
  const up = closes[closes.length - 1] >= closes[0]
  const color = up ? 'var(--color-emerald-400)' : 'var(--color-rose-400)'
  const lastY = height - ((closes[closes.length - 1] - min) / (max - min || 1)) * (height - 2) - 1
  return (
    <svg width={width + 4} height={height} aria-hidden className="overflow-visible">
      <motion.polyline points={pts} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round"
        initial={{ pathLength: 0, opacity: 0.4 }} animate={{ pathLength: 1, opacity: 1 }} transition={{ duration: 0.9, ease: 'easeOut' }} />
      <motion.circle cx={width} cy={lastY} r="2.5" fill={color} initial={{ scale: 0 }} animate={{ scale: 1 }}
        transition={{ delay: 0.85, type: 'spring', stiffness: 400, damping: 18 }} />
    </svg>
  )
}
