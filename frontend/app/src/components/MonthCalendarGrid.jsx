import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

const WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']

const MONTH_NAMES = [
  '',
  'января',
  'февраля',
  'марта',
  'апреля',
  'мая',
  'июня',
  'июля',
  'августа',
  'сентября',
  'октября',
  'ноября',
  'декабря',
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

function ActivityList({ activities, dense = false }) {
  if (!activities?.length) return null
  return (
    <ul className={dense ? 'space-y-0.5' : 'space-y-1.5'}>
      {activities.map((a) => (
        <li key={a.id}>
          <Link
            to={`/activities/${a.id}/`}
            className={`block rounded text-left transition hover:bg-gray-50 ${
              dense ? 'px-0.5 py-0.5' : 'px-1.5 py-1'
            }`}
            onClick={(e) => e.stopPropagation()}
          >
            <span
              className={`block font-medium text-ink ${
                dense ? 'truncate text-[11px] leading-snug' : 'text-sm'
              }`}
            >
              {a.title || 'Тренировка'}
            </span>
            {!dense && (
              <span className="block text-xs text-ink-muted">
                {[a.distance_display, a.duration_display].filter(Boolean).join(' · ')}
              </span>
            )}
          </Link>
        </li>
      ))}
    </ul>
  )
}

function DesktopDayCell({ cell, activities, month, onShowMore }) {
  if (!cell) return <div className="min-h-[5.5rem] border border-transparent" aria-hidden="true" />

  const list = activities || []
  const visible = list.slice(0, 3)
  const extra = list.length - visible.length

  return (
    <div
      className={`min-h-[5.5rem] rounded border p-1.5 ${
        list.length ? 'border-gray-200 bg-white' : 'border-gray-100 bg-gray-50/60'
      }`}
    >
      <div className={`mb-1 text-xs font-semibold ${list.length ? 'text-ink' : 'text-ink-muted'}`}>
        {cell.day}
      </div>
      {visible.length > 0 && <ActivityList activities={visible} dense />}
      {extra > 0 && (
        <button
          type="button"
          className="mt-0.5 w-full rounded px-0.5 py-0.5 text-left text-[11px] font-semibold text-brand hover:bg-brand/5"
          onClick={() => onShowMore(cell, list)}
        >
          ещё {extra}
        </button>
      )}
    </div>
  )
}

function MobileDayCell({ cell, activities, selected, onSelect }) {
  if (!cell) return <div className="aspect-square" aria-hidden="true" />

  const list = activities || []
  const has = list.length > 0
  const isSelected = selected === cell.iso

  return (
    <button
      type="button"
      className={`flex aspect-square w-full flex-col items-center justify-center rounded transition ${
        isSelected ? 'bg-brand/10 ring-1 ring-brand' : has ? 'hover:bg-gray-50' : ''
      }`}
      onClick={() => {
        if (has) onSelect(isSelected ? null : cell.iso)
      }}
      disabled={!has}
      aria-pressed={isSelected}
      aria-label={
        has
          ? `${cell.day}: ${list.length} тренировок`
          : String(cell.day)
      }
    >
      <span className={`text-sm leading-none ${has ? 'font-semibold text-ink' : 'text-ink-muted'}`}>
        {cell.day}
      </span>
      {has && (
        <span className="mt-1 flex flex-wrap justify-center gap-0.5" aria-hidden="true">
          {(list.length > 3 ? list.slice(0, 3) : list).map((a) => (
            <span key={a.id} className="h-1.5 w-1.5 rounded-full bg-brand" />
          ))}
        </span>
      )}
    </button>
  )
}

export default function MonthCalendarGrid({ year, month, days }) {
  const [selectedIso, setSelectedIso] = useState(null)
  const [desktopMore, setDesktopMore] = useState(null)
  const cells = useMemo(() => buildMonthCells(year, month), [year, month])
  const selectedActivities = selectedIso ? days?.[selectedIso] || [] : []

  return (
    <div className="rounded bg-white p-3 shadow-card sm:p-4">
      <div className="mb-2 grid grid-cols-7 gap-1 text-center text-[10px] font-semibold uppercase tracking-wide text-ink-muted sm:mb-3 sm:text-xs">
        {WEEKDAYS.map((d) => (
          <div key={d}>{d}</div>
        ))}
      </div>

      {/* Mobile / tablet: dots */}
      <div className="grid grid-cols-7 gap-1 lg:hidden">
        {cells.map((cell, idx) => (
          <MobileDayCell
            key={cell ? cell.iso : `empty-${idx}`}
            cell={cell}
            activities={cell ? days?.[cell.iso] : null}
            selected={selectedIso}
            onSelect={setSelectedIso}
          />
        ))}
      </div>

      {/* Desktop: titles in cells */}
      <div className="hidden grid-cols-7 gap-1.5 lg:grid">
        {cells.map((cell, idx) => (
          <DesktopDayCell
            key={cell ? cell.iso : `empty-${idx}`}
            cell={cell}
            activities={cell ? days?.[cell.iso] : null}
            month={month}
            onShowMore={(c, list) => setDesktopMore({ cell: c, activities: list })}
          />
        ))}
      </div>

      {selectedIso && selectedActivities.length > 0 && (
        <div className="mt-3 border-t border-gray-100 pt-3 lg:hidden">
          <div className="mb-2 flex items-center justify-between gap-2">
            <h4 className="text-sm font-semibold text-ink">
              {Number(selectedIso.slice(-2))} {MONTH_NAMES[month]}
            </h4>
            <button
              type="button"
              className="text-xs font-medium text-ink-muted hover:text-ink"
              onClick={() => setSelectedIso(null)}
            >
              Закрыть
            </button>
          </div>
          <ActivityList activities={selectedActivities} />
        </div>
      )}

      {desktopMore && (
        <div
          className="fixed inset-0 z-[1200] flex items-center justify-center bg-black/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-label="Тренировки дня"
          onClick={() => setDesktopMore(null)}
        >
          <div
            className="w-full max-w-md rounded bg-white p-4 shadow-card"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-3 flex items-center justify-between gap-2">
              <h4 className="text-base font-bold text-ink">
                {desktopMore.cell.day} {MONTH_NAMES[month]}
              </h4>
              <button
                type="button"
                className="inline-flex h-8 w-8 items-center justify-center rounded text-ink hover:bg-gray-100"
                aria-label="Закрыть"
                onClick={() => setDesktopMore(null)}
              >
                <span className="material-icons text-[20px]" aria-hidden="true">
                  close
                </span>
              </button>
            </div>
            <ActivityList activities={desktopMore.activities} />
          </div>
        </div>
      )}
    </div>
  )
}
