import { useEffect, useRef } from 'react'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  LinearScale,
  Tooltip,
} from 'chart.js'

let registered = false
function ensureChartJs() {
  if (registered) return
  Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip)
  registered = true
}

function formatDurationHours(seconds) {
  const sec = Number(seconds) || 0
  if (sec <= 0) return '0 мин'
  const hours = Math.floor(sec / 3600)
  const minutes = Math.round((sec % 3600) / 60)
  if (hours <= 0) return `${minutes} мин`
  if (minutes === 0) return `${hours} ч`
  return `${hours} ч ${minutes} мин`
}

/** @param {{ day: number, duration_seconds: number }[]} days */
export default function MonthDayChart({ days }) {
  const canvasRef = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    ensureChartJs()
    const canvas = canvasRef.current
    if (!canvas) return undefined

    if (chartRef.current) {
      chartRef.current.destroy()
      chartRef.current = null
    }

    const rows = days || []
    if (!rows.length) return undefined

    const labels = rows.map((d) => String(d.day))
    const values = rows.map((d) => Number(d.duration_seconds) || 0)

    chartRef.current = new Chart(canvas, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          {
            data: values,
            backgroundColor: '#FC5200',
            hoverBackgroundColor: '#E34A00',
            borderRadius: 1,
            maxBarThickness: 12,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => {
                const day = items[0]?.label
                return day ? `${day} число` : ''
              },
              label: (item) => formatDurationHours(item.parsed.y),
            },
          },
        },
        scales: {
          x: {
            grid: { display: false },
            ticks: {
              maxRotation: 0,
              autoSkip: true,
              maxTicksLimit: 16,
              font: { size: 10 },
            },
          },
          y: {
            beginAtZero: true,
            grid: { color: 'rgba(0,0,0,0.06)' },
            ticks: {
              font: { size: 10 },
              maxTicksLimit: 4,
              callback(value) {
                const hours = Number(value) / 3600
                if (!Number.isFinite(hours)) return ''
                if (hours === 0) return '0'
                if (hours < 1) return `${Math.round(hours * 60)}м`
                return Number.isInteger(hours) ? `${hours}ч` : `${hours.toFixed(1)}ч`
              },
            },
          },
        },
      },
    })

    return () => {
      if (chartRef.current) {
        chartRef.current.destroy()
        chartRef.current = null
      }
    }
  }, [days])

  const empty = !(days || []).some((d) => Number(d?.duration_seconds) > 0)

  return (
    <div className="rounded bg-white px-3 py-2 shadow-card">
      <h3 className="mb-1 text-xs font-semibold uppercase tracking-wide text-ink-muted">
        Время по дням
      </h3>
      {empty ? (
        <p className="py-4 text-center text-xs text-ink-muted">Нет тренировок в этом месяце</p>
      ) : (
        <div className="h-24 sm:h-28">
          <canvas ref={canvasRef} />
        </div>
      )}
    </div>
  )
}
