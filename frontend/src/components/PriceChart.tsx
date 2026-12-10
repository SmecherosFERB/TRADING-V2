import { useEffect, useRef } from 'react'
import {
  CandlestickSeries, ColorType, HistogramSeries, LineStyle, createChart, createSeriesMarkers,
  type IChartApi, type UTCTimestamp,
} from 'lightweight-charts'
import type { Bar } from '../lib/types'
import { cssColor, useTheme } from '../lib/theme'

export interface Level { price: number; color: string; title: string; dashed?: boolean }

/** Canvas cannot read CSS variables: 'var(--color-x)' becomes the theme's current value. */
const resolve = (c: string) => {
  const m = /^var\((--[\w-]+)\)$/.exec(c)
  return m ? cssColor(m[1], '#888888') : c
}
const alpha = (c: string, a: number) => /^#[0-9a-f]{6}$/i.test(c) ? c + Math.round(a * 255).toString(16).padStart(2, '0') : c

const toTime = (iso: string) => (Date.parse(`${iso}T00:00:00Z`) / 1000) as UTCTimestamp

export function PriceChart({ bars, levels, markerDate, height = 420 }: {
  bars: Bar[]; levels: Level[]; markerDate?: string; height?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  const theme = useTheme()
  useEffect(() => {
    if (!ref.current || !bars.length) return
    const up = resolve('var(--color-emerald-400)'), down = resolve('var(--color-rose-400)')
    const line = resolve('var(--color-zinc-800)'), text = resolve('var(--color-zinc-400)')
    const chart: IChartApi = createChart(ref.current, {
      height,
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: text, fontFamily: 'IBM Plex Sans Variable, sans-serif' },
      grid: { vertLines: { color: alpha(line, 0.5) }, horzLines: { color: alpha(line, 0.5) } },
      rightPriceScale: { borderColor: line },
      timeScale: { borderColor: line },
      crosshair: { mode: 0 },
    })
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false,
    })
    candles.setData(bars.map((b) => ({ time: toTime(b.time), open: b.open, high: b.high, low: b.low, close: b.close })))
    const vol = chart.addSeries(HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' } })
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
    vol.setData(bars.map((b) => ({ time: toTime(b.time), value: b.volume, color: alpha(b.close >= b.open ? up : down, 0.27) })))
    for (const l of levels)
      candles.createPriceLine({ price: l.price, color: resolve(l.color), lineWidth: 1, lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid, axisLabelVisible: true, title: l.title })
    if (markerDate)
      createSeriesMarkers(candles, [{ time: toTime(markerDate), position: 'belowBar', color: resolve('var(--color-amber-400)'), shape: 'arrowUp' }])
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [bars, levels, markerDate, height, theme])
  return <div ref={ref} className="w-full" style={{ height }} />
}
