import { useEffect, useRef } from 'react'
import {
  CandlestickSeries, ColorType, HistogramSeries, LineStyle, createChart, createSeriesMarkers,
  type IChartApi, type UTCTimestamp,
} from 'lightweight-charts'
import type { Bar } from '../lib/types'

export interface Level { price: number; color: string; title: string; dashed?: boolean }

const toTime = (iso: string) => (Date.parse(`${iso}T00:00:00Z`) / 1000) as UTCTimestamp

export function PriceChart({ bars, levels, markerDate, height = 420 }: {
  bars: Bar[]; levels: Level[]; markerDate?: string; height?: number
}) {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!ref.current || !bars.length) return
    const chart: IChartApi = createChart(ref.current, {
      height,
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: 'transparent' }, textColor: '#a1a1aa', fontFamily: 'Inter Variable, sans-serif' },
      grid: { vertLines: { color: '#27272a55' }, horzLines: { color: '#27272a55' } },
      rightPriceScale: { borderColor: '#27272a' },
      timeScale: { borderColor: '#27272a' },
      crosshair: { mode: 0 },
    })
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: '#34d399', downColor: '#fb7185', wickUpColor: '#34d399', wickDownColor: '#fb7185', borderVisible: false,
    })
    candles.setData(bars.map((b) => ({ time: toTime(b.time), open: b.open, high: b.high, low: b.low, close: b.close })))
    const vol = chart.addSeries(HistogramSeries, { priceScaleId: 'vol', priceFormat: { type: 'volume' } })
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
    vol.setData(bars.map((b) => ({ time: toTime(b.time), value: b.volume, color: b.close >= b.open ? '#34d39944' : '#fb718544' })))
    for (const l of levels)
      candles.createPriceLine({ price: l.price, color: l.color, lineWidth: 1, lineStyle: l.dashed ? LineStyle.Dashed : LineStyle.Solid, axisLabelVisible: true, title: l.title })
    if (markerDate)
      createSeriesMarkers(candles, [{ time: toTime(markerDate), position: 'belowBar', color: '#fbbf24', shape: 'arrowUp', text: 'Signal' }])
    chart.timeScale().fitContent()
    return () => chart.remove()
  }, [bars, levels, markerDate, height])
  return <div ref={ref} className="w-full" style={{ height }} />
}
