import { useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

const MONTH_SHORT = [
  '', 'янв', 'фев', 'мар', 'апр', 'май', 'июн',
  'июл', 'авг', 'сен', 'окт', 'ноя', 'дек',
]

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

function buildMonthCells(year, month) {
  const first = new Date(year, month - 1, 1)
  const daysInMonth = new Date(year, month, 0).getDate()
  const startOffset = (first.getDay() + 6) % 7
  const cells = []
  for (let i = 0; i < startOffset; i += 1) cells.push(null)
  for (let day = 1; day <= daysInMonth; day += 1) {
    const iso = `${year}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
    cells.push({ day, iso })
  }
  while (cells.length % 7 !== 0) cells.push(null)
  return cells
}

function buildDayMarkers(activities, planned) {
  const markers = []
  for (const a of activities || []) {
    markers.push({ key: `a-${a.id}`, kind: 'activity' })
  }
  for (const p of planned || []) {
    markers.push({ key: `p-${p.id}`, kind: 'planned' })
  }
  return markers.slice(0, 3)
}

function DayLinks({ activities, planned }) {
  const hasActivities = activities?.length > 0
  const hasPlanned = planned?.length > 0
  if (!hasActivities && !hasPlanned) return null
  return (
    <div className="space-y-2">
      {hasActivities && (
        <ul className="space-y-1">
          {activities.map((a) => (
            <li key={`a-${a.id}`}>
              <Link
                to={`/activities/${a.id}/`}
                className="block rounded px-1 py-0.5 text-left transition hover:bg-gray-50"
                onClick={(e) => e.stopPropagation()}
              >
                <span className="block text-[11px] font-medium leading-snug text-ink">
                  {a.title || 'Тренировка'}
                </span>
                <span className="block text-[10px] text-ink-muted">
                  {[a.distance_display, a.duration_display].filter(Boolean).join(' · ')}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {hasPlanned && (
        <ul className="space-y-1">
          {planned.map((p) => (
            <li key={`p-${p.id}`}>
              <Link
                to={`/plan/workouts/${p.id}/`}
                className="block rounded px-1 py-0.5 text-left transition hover:bg-gray-50"
                onClick={(e) => e.stopPropagation()}
              >
                <span className="block text-[11px] font-medium leading-snug text-ink-muted">
                  {p.name || 'План'}
                </span>
                {p.duration_display && (
                  <span className="block text-[10px] text-ink-muted">{p.duration_display}</span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function MiniDayCell({ cell, activities, planned }) {
  const activityList = activities || []
  const plannedList = planned || []
  const has = activityList.length > 0 || plannedList.length > 0
  const markers = buildDayMarkers(activityList, plannedList)
  const cellRef = useRef(null)
  const tipRef = useRef(null)
  const [open, setOpen] = useState(false)
  const [placement, setPlacement] = useState('below')

  useLayoutEffect(() => {
    if (!open || !cellRef.current || !tipRef.current) return
    const cellRect = cellRef.current.getBoundingClientRect()
    const tipHeight = tipRef.current.offsetHeight
    const gap = 4
    const spaceBelow = window.innerHeight - cellRect.bottom
    setPlacement(spaceBelow >= tipHeight + gap ? 'below' : 'above')
  }, [open, activityList.length, plannedList.length])

  if (!cell) return <div className="aspect-square" aria-hidden="true" />

  const labels = [
    ...activityList.map((a) => a.title || 'Тренировка'),
    ...plannedList.map((p) => p.name || 'План'),
  ]

  return (
    <div
      ref={cellRef}
      className="relative aspect-square"
      onMouseEnter={() => {
        if (has) setOpen(true)
      }}
      onMouseLeave={() => setOpen(false)}
    >
      <div
        className={`flex h-full w-full flex-col items-center justify-center rounded text-[11px] leading-none ${
          has ? 'font-semibold text-ink' : 'text-ink-muted'
        }`}
        aria-label={has ? `${cell.day}: ${labels.join(', ')}` : String(cell.day)}
      >
        <span>{cell.day}</span>
        {markers.length > 0 && (
          <span className="mt-0.5 flex gap-0.5" aria-hidden="true">
            {markers.map((m) => (
              <span
                key={m.key}
                className={`h-1 w-1 rounded-full ${m.kind === 'planned' ? 'bg-ink' : 'bg-brand'}`}
              />
            ))}
          </span>
        )}
      </div>
      {has && open && (
        <div
          ref={tipRef}
          className={`absolute left-1/2 z-20 w-48 -translate-x-1/2 ${
            placement === 'above' ? 'bottom-full pb-1' : 'top-full pt-1'
          }`}
        >
          <div
            className="rounded border border-gray-200 bg-white p-2 text-left shadow-card"
            role="tooltip"
          >
            <DayLinks activities={activityList} planned={plannedList} />
          </div>
        </div>
      )}
    </div>
  )
}

export default function YearMonthCard({ year, monthData }) {
  const month = monthData?.month || 1
  const to = `/calendar/${year}/${month}/`
  const days = monthData?.days || {}
  const plannedDays = monthData?.planned_days || {}
  const hasActivities = Object.keys(days).length > 0
  const hasPlanned = Object.keys(plannedDays).length > 0
  const hasWorkouts = hasActivities || hasPlanned
  const cells = useMemo(() => buildMonthCells(year, month), [year, month])

  return (
    <article
      className={`rounded bg-white shadow-card ${hasWorkouts ? '' : 'opacity-70'}`}
    >
      {/* Mobile: short name */}
      <Link
        to={to}
        className="flex flex-col items-center justify-center px-2 py-3 transition hover:bg-gray-50 lg:hidden"
      >
        <span className="text-sm font-bold uppercase tracking-wide text-ink">
          {MONTH_SHORT[month]}
        </span>
        {hasWorkouts && (
          <span
            className={`mt-1 h-1.5 w-1.5 rounded-full ${hasActivities ? 'bg-brand' : 'bg-ink'}`}
            aria-hidden="true"
          />
        )}
      </Link>

      {/* Desktop: detailed mini-calendar */}
      <div className="hidden lg:block">
        <Link to={to} className="block px-4 pt-4 transition hover:bg-gray-50">
          <h3 className="text-base font-bold text-ink">{MONTH_FULL[month]}</h3>
          <p className="mt-0.5 text-xs text-ink-muted">
            {monthData?.distance_display || '0 км'}
            {' · '}
            {monthData?.duration_display || '0:00'}
          </p>
        </Link>
        <div className="mt-3 px-3 pb-4">
          <div className="mb-1 grid grid-cols-7 gap-0.5 text-center text-[10px] font-semibold uppercase tracking-wide text-ink-muted">
            {WEEKDAYS.map((d) => (
              <div key={d}>{d}</div>
            ))}
          </div>
          <div className="grid grid-cols-7 gap-0.5">
            {cells.map((cell, idx) => (
              <MiniDayCell
                key={cell ? cell.iso : `empty-${idx}`}
                cell={cell}
                activities={cell ? days[cell.iso] : null}
                planned={cell ? plannedDays[cell.iso] : null}
              />
            ))}
          </div>
        </div>
      </div>
    </article>
  )
}
