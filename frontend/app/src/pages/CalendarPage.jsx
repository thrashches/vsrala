import { useEffect, useMemo, useState } from 'react'
import { calendarApi } from '../api/endpoints'
import PageContainer from '../components/PageContainer'
import { ProfileSkeleton } from '../components/skeletons'
import YearMonthCard from '../components/YearMonthCard'
import YearWeekChart from '../components/YearWeekChart'

function StatCard({ label, value }) {
  return (
    <div className="rounded bg-white px-3 py-2 shadow-card">
      <div className="text-[10px] font-normal uppercase tracking-wide text-ink-muted">{label}</div>
      <div className="mt-0.5 text-base font-bold leading-tight text-ink">{value ?? '—'}</div>
    </div>
  )
}

export default function CalendarPage() {
  const [year, setYear] = useState(null)
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    setError('')
    calendarApi
      .me(year ? { year } : {})
      .then((payload) => {
        if (cancelled) return
        setData(payload)
        if (year == null && payload?.year != null) setYear(payload.year)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Не удалось загрузить календарь')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [year])

  const years = data?.years || []
  const yearIndex = useMemo(
    () => (year == null ? -1 : years.indexOf(year)),
    [years, year],
  )
  const canPrev = yearIndex >= 0 && yearIndex < years.length - 1
  const canNext = yearIndex > 0

  function goPrev() {
    if (!canPrev) return
    setYear(years[yearIndex + 1])
  }

  function goNext() {
    if (!canNext) return
    setYear(years[yearIndex - 1])
  }

  if (loading && !data) return <ProfileSkeleton />

  if (error && !data) {
    return (
      <PageContainer variant="calendar" className="py-4 text-sm text-red-700">
        {error}
      </PageContainer>
    )
  }

  const totals = data?.totals || {}
  const months = data?.months || []

  return (
    <PageContainer variant="calendar" className="py-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <button
          type="button"
          className="inline-flex h-8 w-8 items-center justify-center rounded text-ink transition hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
          aria-label="Предыдущий год"
          disabled={!canPrev}
          onClick={goPrev}
        >
          <span className="material-icons text-[22px] leading-none" aria-hidden="true">
            chevron_left
          </span>
        </button>
        <h2 className="text-xl font-bold text-ink">{data?.year ?? year}</h2>
        <button
          type="button"
          className="inline-flex h-8 w-8 items-center justify-center rounded text-ink transition hover:bg-gray-100 disabled:cursor-not-allowed disabled:opacity-30"
          aria-label="Следующий год"
          disabled={!canNext}
          onClick={goNext}
        >
          <span className="material-icons text-[22px] leading-none" aria-hidden="true">
            chevron_right
          </span>
        </button>
      </div>

      {error && <p className="mb-3 text-sm text-red-700">{error}</p>}

      <section className="mb-3">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <StatCard label="Дистанция" value={totals.distance_display} />
          <StatCard label="Время" value={totals.duration_display} />
          <StatCard label="Тренировок" value={totals.count_display} />
          <StatCard label="Набор" value={totals.elevation_display} />
        </div>
      </section>

      <section className="mb-4">
        <YearWeekChart weeks={data?.weeks} />
      </section>

      <section>
        <div className="grid grid-cols-4 gap-2 lg:grid-cols-2 xl:grid-cols-3">
          {months.map((m) => (
            <YearMonthCard key={m.month} year={data?.year ?? year} monthData={m} />
          ))}
        </div>
      </section>
    </PageContainer>
  )
}
