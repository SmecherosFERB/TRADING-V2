import { motion } from 'motion/react'
import { useCountUp } from './motion'

export function scoreColor(score: number) {
  if (score >= 65) return 'var(--color-emerald-400)'
  if (score >= 45) return 'var(--color-amber-400)'
  if (score >= 30) return 'var(--color-orange-400)'
  return 'var(--color-rose-400)'
}

/** A gauge that sweeps to the score (and counts up) when it appears or changes. */
export function ScoreRing({ score, size = 72 }: { score: number; size?: number }) {
  const r = (size - 8) / 2
  const c = 2 * Math.PI * r
  const pct = Math.max(0, Math.min(100, score)) / 100
  const color = scoreColor(score)
  const shown = useCountUp(score, 1.1)
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="shrink-0" aria-hidden>
      <circle cx={size / 2} cy={size / 2} r={r} stroke="var(--color-zinc-800)" strokeWidth="6" fill="none" />
      {[25, 50, 75].map((t) => (
        <line key={t} x1={size / 2} y1={4} x2={size / 2} y2={9} stroke="var(--color-zinc-900)" strokeWidth="1.5"
          transform={`rotate(${t * 3.6} ${size / 2} ${size / 2})`} />
      ))}
      <motion.circle cx={size / 2} cy={size / 2} r={r} stroke={color} strokeWidth="6" fill="none" strokeLinecap="round"
        strokeDasharray={`${c} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
        initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - pct) }}
        transition={{ duration: 1.1, ease: [0.22, 1, 0.36, 1] }}
        style={{ filter: `drop-shadow(0 0 6px ${color}55)` }} />
      <text x="50%" y="50%" dominantBaseline="central" textAnchor="middle" className="num fill-zinc-100 text-lg font-semibold">
        {Math.round(shown)}
      </text>
    </svg>
  )
}
