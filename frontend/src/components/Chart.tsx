import { useEffect, useRef } from 'react'
import {
  AreaSeries,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  LineStyle,
  createChart,
  type AreaData,
  type CandlestickData,
  type HistogramData,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from 'lightweight-charts'
import type { OHLCCandle } from '../types/market'

export type ChartMode = 'line' | 'candle'
export type DrawTool = 'none' | 'sr'

interface ChartProps {
  candles: OHLCCandle[]
  height?: number
  mode?: ChartMode
  showBB?: boolean
  drawTool?: DrawTool
}

function readTheme(): 'light' | 'dark' {
  if (typeof document === 'undefined') return 'light'
  return document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'
}

function themeColors(theme: 'light' | 'dark', gain: boolean) {
  if (theme === 'dark') {
    return {
      background: 'transparent',
      text: '#C8BFA9',
      grid: 'rgba(245, 241, 232, 0.05)',
      border: 'rgba(245, 241, 232, 0.10)',
      lineColor: gain ? '#45C28B' : '#FF7D52',
      topColor: gain ? 'rgba(69,194,139,0.22)' : 'rgba(255,125,82,0.22)',
      bottomColor: 'rgba(0,0,0,0)',
      volume: gain ? 'rgba(69,194,139,0.18)' : 'rgba(255,125,82,0.18)',
      upColor: '#45C28B',
      downColor: '#FF7D52',
      wickUp: 'rgba(69,194,139,0.9)',
      wickDown: 'rgba(255,125,82,0.9)',
      bbMiddle: 'rgba(245,241,232,0.45)',
      bbBand: 'rgba(99,179,237,0.55)',
      srLine: '#F6C90E',
    }
  }
  return {
    background: 'transparent',
    text: '#4A433C',
    grid: 'rgba(26,24,21,0.05)',
    border: 'rgba(26,24,21,0.10)',
    lineColor: gain ? '#0E5C3A' : '#B8431F',
    topColor: gain ? 'rgba(14,92,58,0.10)' : 'rgba(184,67,31,0.10)',
    bottomColor: 'rgba(255,255,255,0)',
    volume: gain ? 'rgba(14,92,58,0.16)' : 'rgba(184,67,31,0.16)',
    upColor: '#0E5C3A',
    downColor: '#B8431F',
    wickUp: 'rgba(14,92,58,0.85)',
    wickDown: 'rgba(184,67,31,0.85)',
    bbMiddle: 'rgba(26,24,21,0.35)',
    bbBand: 'rgba(37,99,235,0.6)',
    srLine: '#D97706',
  }
}

function toUnixTime(iso: string): UTCTimestamp {
  const stamp = iso.length === 10 ? `${iso}T00:00:00Z` : iso
  return Math.floor(new Date(stamp).getTime() / 1000) as UTCTimestamp
}

function sortedCandles(candles: OHLCCandle[]) {
  return [...candles].sort((a, b) => new Date(a.time).getTime() - new Date(b.time).getTime())
}

function detectGain(sorted: OHLCCandle[]): boolean {
  if (sorted.length < 2) return true
  return sorted[sorted.length - 1].close >= sorted[0].close
}

interface BBPoint { time: string; upper: number; middle: number; lower: number }

function computeBollingerBands(sorted: OHLCCandle[], period = 20, mult = 2): BBPoint[] {
  const result: BBPoint[] = []
  for (let i = period - 1; i < sorted.length; i++) {
    const closes = sorted.slice(i - period + 1, i + 1).map((c) => c.close)
    const mean = closes.reduce((a, b) => a + b, 0) / period
    const variance = closes.reduce((acc, c) => acc + (c - mean) ** 2, 0) / period
    const sd = Math.sqrt(variance)
    result.push({ time: sorted[i].time, upper: mean + mult * sd, middle: mean, lower: mean - mult * sd })
  }
  return result
}

function Chart({ candles, height = 360, mode = 'line', showBB = false, drawTool = 'none' }: ChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<IChartApi | null>(null)
  const priceSeriesRef = useRef<ISeriesApi<'Area'> | ISeriesApi<'Candlestick'> | null>(null)
  const volumeSeriesRef = useRef<ISeriesApi<'Histogram'> | null>(null)
  const bbUpperRef = useRef<ISeriesApi<'Line'> | null>(null)
  const bbMiddleRef = useRef<ISeriesApi<'Line'> | null>(null)
  const bbLowerRef = useRef<ISeriesApi<'Line'> | null>(null)

  // Create/recreate chart instance when structural props change
  useEffect(() => {
    const el = containerRef.current
    if (!el) return

    const colors = themeColors(readTheme(), true)
    const chart = createChart(el, {
      width: el.clientWidth,
      height,
      layout: {
        background: { color: colors.background },
        textColor: colors.text,
        fontFamily: 'Inter, system-ui, sans-serif',
        fontSize: 11,
      },
      grid: {
        vertLines: { color: colors.grid },
        horzLines: { color: colors.grid },
      },
      rightPriceScale: { borderColor: colors.border },
      timeScale: { borderColor: colors.border, timeVisible: true, secondsVisible: false },
      crosshair: { mode: 1 },
    })

    if (mode === 'candle') {
      const candleSeries = chart.addSeries(CandlestickSeries, {
        upColor: colors.upColor,
        downColor: colors.downColor,
        wickUpColor: colors.wickUp,
        wickDownColor: colors.wickDown,
        borderVisible: false,
        priceLineVisible: true,
        lastValueVisible: true,
      })
      priceSeriesRef.current = candleSeries
    } else {
      const areaSeries = chart.addSeries(AreaSeries, {
        lineColor: colors.lineColor,
        topColor: colors.topColor,
        bottomColor: colors.bottomColor,
        lineWidth: 2,
        crosshairMarkerVisible: true,
        crosshairMarkerRadius: 5,
        priceLineVisible: true,
        lastValueVisible: true,
      })
      priceSeriesRef.current = areaSeries
    }

    const volumeSeries = chart.addSeries(HistogramSeries, {
      color: colors.volume,
      priceFormat: { type: 'volume' },
      priceScaleId: 'vol',
    })
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.88, bottom: 0 } })
    volumeSeriesRef.current = volumeSeries

    if (showBB) {
      bbUpperRef.current = chart.addSeries(LineSeries, {
        color: colors.bbBand,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        lastValueVisible: false,
        priceLineVisible: false,
        crosshairMarkerVisible: false,
        title: 'BB+',
      })
      bbMiddleRef.current = chart.addSeries(LineSeries, {
        color: colors.bbMiddle,
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        lastValueVisible: false,
        priceLineVisible: false,
        crosshairMarkerVisible: false,
        title: 'SMA20',
      })
      bbLowerRef.current = chart.addSeries(LineSeries, {
        color: colors.bbBand,
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        lastValueVisible: false,
        priceLineVisible: false,
        crosshairMarkerVisible: false,
        title: 'BB-',
      })
    } else {
      bbUpperRef.current = null
      bbMiddleRef.current = null
      bbLowerRef.current = null
    }

    // S/R draw tool — single-click adds a horizontal price line
    if (drawTool === 'sr') {
      const srColor = themeColors(readTheme(), true).srLine
      chart.subscribeClick((param) => {
        if (!param.point || !priceSeriesRef.current) return
        const price = priceSeriesRef.current.coordinateToPrice(param.point.y)
        if (price === null) return
        priceSeriesRef.current.createPriceLine({
          price,
          color: srColor,
          lineWidth: 1,
          lineStyle: LineStyle.Dashed,
          axisLabelVisible: true,
          title: 'S/R',
        })
      })
    }

    chartRef.current = chart

    const resize = () => chart.applyOptions({ width: el.clientWidth })
    const ro = new ResizeObserver(resize)
    ro.observe(el)

    return () => {
      ro.disconnect()
      chart.remove()
      chartRef.current = null
      priceSeriesRef.current = null
      volumeSeriesRef.current = null
      bbUpperRef.current = null
      bbMiddleRef.current = null
      bbLowerRef.current = null
    }
  }, [height, mode, showBB, drawTool])

  // Populate data whenever candles, mode, or BB toggle changes
  useEffect(() => {
    const priceSeries = priceSeriesRef.current
    const volumeSeries = volumeSeriesRef.current
    const chart = chartRef.current
    if (!priceSeries || !volumeSeries || !chart) return

    const sorted = sortedCandles(candles)
    const gain = detectGain(sorted)
    const colors = themeColors(readTheme(), gain)

    if (mode === 'line') {
      ;(priceSeries as ISeriesApi<'Area'>).applyOptions({
        lineColor: colors.lineColor,
        topColor: colors.topColor,
        bottomColor: colors.bottomColor,
      })
      const areaData: AreaData[] = sorted.map((c) => ({ time: toUnixTime(c.time), value: c.close }))
      ;(priceSeries as ISeriesApi<'Area'>).setData(areaData)
    } else {
      const candleData: CandlestickData[] = sorted.map((c) => ({
        time: toUnixTime(c.time),
        open: c.open,
        high: c.high,
        low: c.low,
        close: c.close,
      }))
      ;(priceSeries as ISeriesApi<'Candlestick'>).setData(candleData)
    }

    const volumeData: HistogramData[] = sorted.map((c) => ({
      time: toUnixTime(c.time),
      value: c.volume,
      color: colors.volume,
    }))
    volumeSeries.setData(volumeData)

    if (showBB && bbUpperRef.current && bbMiddleRef.current && bbLowerRef.current) {
      const bands = computeBollingerBands(sorted)
      const upperData: AreaData[] = bands.map((b) => ({ time: toUnixTime(b.time), value: b.upper }))
      const middleData: AreaData[] = bands.map((b) => ({ time: toUnixTime(b.time), value: b.middle }))
      const lowerData: AreaData[] = bands.map((b) => ({ time: toUnixTime(b.time), value: b.lower }))
      bbUpperRef.current.setData(upperData)
      bbMiddleRef.current.setData(middleData)
      bbLowerRef.current.setData(lowerData)
    }

    if (sorted.length > 0) chart.timeScale().fitContent()
  }, [candles, mode, showBB])

  return (
    <div
      ref={containerRef}
      className={`chart-host${drawTool === 'sr' ? ' chart-host--draw' : ''}`}
      style={{ width: '100%', height }}
      title={drawTool === 'sr' ? 'Click pentru a adăuga linie S/R' : undefined}
    />
  )
}

export default Chart
