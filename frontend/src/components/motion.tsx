import { useEffect, useRef, useState } from 'react'
import { animate, useReducedMotion } from 'motion/react'

/** The value, counting to each new value when it changes (instantly with reduced motion). */
export function useCountUp(value: number, duration = 0.9): number {
  const reduce = useReducedMotion()
  const [shown, setShown] = useState(0)
  const from = useRef(0)
  useEffect(() => {
    if (reduce) { from.current = value; return }
    const c = animate(from.current, value, { duration, ease: [0.22, 1, 0.36, 1], onUpdate: setShown })
    from.current = value
    return () => c.stop()
  }, [value, duration, reduce])
  return reduce ? value : shown
}

export function AnimatedNumber({ value, format = (v) => String(Math.round(v)), duration = 0.9, className }:
  { value: number; format?: (v: number) => string; duration?: number; className?: string }) {
  return <span className={className}>{format(useCountUp(value, duration))}</span>
}
