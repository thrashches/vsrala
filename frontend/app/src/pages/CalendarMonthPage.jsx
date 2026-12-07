import { useEffect, useMemo, useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'
import { calendarApi } from '../api/endpoints'
import MonthCalendarGrid from '../components/MonthCalendarGrid'
import MonthDayChart from '../components/MonthDayChart'
import PageContainer from '../components/PageContainer'
import { ProfileSkeleton } from '../components/skeletons'

const MONTH_FULL = [
  '',
  'Январь',
  'Февраль',
  'Март',
  'Апрель',
  'Май',
  'Июнь',
  'Июль',
  'Август',
  'Сентябрь',
  'Октябрь',
  'Ноябрь',
  'Декабрь',
]

function StatCard({ label, value }) {
  return (
    <div className="rounded bg-white px-3 py-2 shadow-card">
      <div className="text-[10px] font-normal uppercase tracking-wide text-ink-muted">{label}</div>
      <div className="mt-0.5 text-base font-bold leading-tight text-ink">{value ?? '—'}</div>
    </div>
  )
}

function buildDaySeries(year, month, daysMap) {
  const daysInMonth = new Date(year, month, 0).getDate()
  const series = []
  for (let day = 1; day <= daysInMonth; day += 1) {
    const iso = `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
    const activities = daysMap?.[iso] || []
    const duration_seconds = activities.reduce(
      (sum, a) => sum + (Number(a.duration_seconds) || 0),
      0,
    )
    series.push({ day, duration_seconds })
  }
  return series
}

export default function CalendarMonthPage() {
  const params = useParams()
  const year = Number(params.year)
  const month = Number(params.month)
  const valid = Number.isInteger(year) && year >= 1970 && year <= 2100
    && Number.isInteger(month) && month >= 1 && month <= 12

  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!valid) return undefined
    let cancelled = false
    setLoading(true)
    setError('')
    calendarApi
      .me({ year })
      .then((payload) => {
        if (!cancelled) setData(payload)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Не удалось загрузить месяц')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [year, valid])

  const monthData = useMemo(
    () => (data?.months || []).find((m) => m.month === month) || null,
    [data, month],
  )

  const daySeries = useMemo(
    () => (valid ? buildDaySeries(year, month, monthData?.days) : []),
    [valid, year, month, monthData],
  )

  if (!valid) return <Navigate to="/calendar/" replace />

  if (loading && !data) return <ProfileSkeleton />

  if (error && !data) {
    return (
      <PageContainer variant="calendar" className="py-4 text-sm text-red-700">
        {error}
      </PageContainer>
    )
  }

  const prevMonth = month === 1 ? 12 : month - 1
  const prevYear = month === 1 ? year - 1 : year
  const nextMonth = month === 12 ? 1 : month + 1
  const nextYear = month === 12 ? year + 1 : year
  const allowPrev = prevYear >= 1970
  const allowNext = nextYear <= 2100

  return (
    <PageContainer variant="calendar" className="py-4">
      <div className="mb-3 flex items-center gap-2">
        <Link
          to="/calendar/"
          className="inline-flex h-8 w-8 items-center justify-center rounded text-ink transition hover:bg-gray-100"
          aria-label="К году"
          title="К году"
        >
          <span className="material-icons text-[22px] leading-none" aria-hidden="true">
            arrow_back
          </span>
        </Link>

        <div className="flex min-w-0 flex-1 items-center justify-between gap-2">
          <Link
            to={allowPrev ? `/calendar/${prevYear}/${prevMonth}/` : '#'}
            className={`inline-flex h-8 w-8 items-center justify-center rounded text-ink transition hover:bg-gray-100 ${
              allowPrev ? '' : 'pointer-events-none opacity-30'
            }`}
            aria-label="Предыдущий месяц"
            aria-disabled={!allowPrev}
            onClick={(e) => {
              if (!allowPrev) e.preventDefault()
            }}
          >
            <span className="material-icons text-[22px] leading-none" aria-hidden="true">
              chevron_left
            </span>
          </Link>
          <h2 className="truncate text-center text-xl font-bold text-ink">
            {MONTH_FULL[month]} {year}
          </h2>
          <Link
            to={allowNext ? `/calendar/${nextYear}/${nextMonth}/` : '#'}
            className={`inline-flex h-8 w-8 items-center justify-center rounded text-ink transition hover:bg-gray-100 ${
              allowNext ? '' : 'pointer-events-none opacity-30'
            }`}
            aria-label="Следующий месяц"
            aria-disabled={!allowNext}
            onClick={(e) => {
              if (!allowNext) e.preventDefault()
            }}
          >
            <span className="material-icons text-[22px] leading-none" aria-hidden="true">
              chevron_right
            </span>
          </Link>
        </div>
      </div>

      {error && <p className="mb-3 text-sm text-red-700">{error}</p>}

      <section className="mb-3">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <StatCard label="Дистанция" value={monthData?.distance_display} />
          <StatCard label="Время" value={monthData?.duration_display} />
          <StatCard
            label="Тренировок"
            value={String(
              Object.values(monthData?.days || {}).reduce((n, list) => n + list.length, 0),
            )}
          />
        </div>
      </section>

      <section className="mb-4">
        <MonthDayChart days={daySeries} />
      </section>

      <MonthCalendarGrid
        year={year}
        month={month}
        days={monthData?.days || {}}
        plannedDays={monthData?.planned_days || {}}
      />
    </PageContainer>
  )
}
