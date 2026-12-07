import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { planApi, workoutsApi } from '../api/endpoints'
import ConfirmModal from '../components/ConfirmModal'
import PageContainer from '../components/PageContainer'
import PlannedWorkoutHoverPreview from '../components/PlannedWorkoutHoverPreview'
import { useAuth } from '../hooks/AuthContext'
import { formatDurationHuman } from '../lib/intervalsSyntax'
import { ProfileSkeleton } from '../components/skeletons'

const WEEKDAYS = ['пн', 'вт', 'ср', 'чт', 'пт', 'сб', 'вс']
const MONTHS = [
  'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря',
]
const MONTH_TITLE = [
  'Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь',
  'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь',
]

function isoDate(d) {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

function parseIso(iso) {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y, m - 1, d)
}

function mondayOf(d) {
  const copy = new Date(d)
  const day = (copy.getDay() + 6) % 7
  copy.setDate(copy.getDate() - day)
  copy.setHours(0, 0, 0, 0)
  return copy
}

function addDays(d, n) {
  const copy = new Date(d)
  copy.setDate(copy.getDate() + n)
  return copy
}

function weekRangeLabel(weekStartIso, weekEndIso) {
  const a = parseIso(weekStartIso)
  const b = parseIso(weekEndIso)
  if (a.getMonth() === b.getMonth()) {
    return `${a.getDate()}–${b.getDate()} ${MONTHS[a.getMonth()]}`
  }
  return `${a.getDate()} ${MONTHS[a.getMonth()]} – ${b.getDate()} ${MONTHS[b.getMonth()]}`
}

function ProgressBar({ label, actual, planned, unit }) {
  const p = Number(planned) || 0
  const a = Number(actual) || 0
  const max = Math.max(p, a, 1)
  const plannedPct = Math.min(100, (p / max) * 100)
  const actualPct = Math.min(100, (a / max) * 100)
  return (
    <div className="space-y-0.5">
      <div className="flex justify-between gap-1 text-[10px] text-ink-muted">
        <span>{label}</span>
        <span>
          {unit(a)}
          {p ? ` / ${unit(p)}` : ''}
        </span>
      </div>
      <div className="relative h-1.5 overflow-hidden rounded bg-gray-200">
        <div
          className="absolute inset-y-0 left-0 bg-brand/30"
          style={{ width: `${plannedPct}%` }}
        />
        <div
          className="absolute inset-y-0 left-0 bg-brand"
          style={{ width: `${actualPct}%` }}
        />
      </div>
    </div>
  )
}

function PlannedChip({ item, ftp, onDelete, navigate }) {
  const ref = useRef(null)
  const [preview, setPreview] = useState(null)

  function showPreview() {
    const el = ref.current
    if (!el) return
    const rect = el.getBoundingClientRect()
    setPreview({
      left: rect.left,
      top: rect.top,
      width: rect.width,
      height: rect.height,
      right: rect.right,
      bottom: rect.bottom,
    })
  }

  function hidePreview() {
    setPreview(null)
  }

  return (
    <>
      <div
        ref={ref}
        draggable
        onDragStart={(e) => {
          hidePreview()
          e.dataTransfer.setData('text/planned-id', String(item.id))
          e.dataTransfer.effectAllowed = 'move'
        }}
        className="group relative cursor-grab rounded bg-brand/10 py-1 pl-1.5 pr-7 text-[11px] leading-snug text-ink active:cursor-grabbing"
        onClick={() => navigate(`/plan/workouts/${item.id}/`)}
        onMouseEnter={showPreview}
        onMouseLeave={hidePreview}
        onFocus={showPreview}
        onBlur={hidePreview}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => {
          if (e.key === 'Enter') navigate(`/plan/workouts/${item.id}/`)
        }}
      >
        <div className="absolute right-0.5 top-0.5 z-10 flex gap-0 opacity-100 sm:opacity-0 sm:group-hover:opacity-100">
          <button
            type="button"
            className="rounded p-0.5 text-ink-muted hover:bg-white/80 hover:text-brand"
            title="Редактировать"
            aria-label="Редактировать"
            onClick={(e) => {
              e.stopPropagation()
              navigate(`/plan/workouts/${item.id}/`)
            }}
          >
            <span className="material-icons text-[14px] leading-none">edit</span>
          </button>
          <button
            type="button"
            className="rounded p-0.5 text-ink-muted hover:bg-white/80 hover:text-red-600"
            title="Удалить"
            aria-label="Удалить"
            onClick={(e) => {
              e.stopPropagation()
              onDelete?.(item)
            }}
          >
            <span className="material-icons text-[14px] leading-none">delete</span>
          </button>
        </div>
        <div className="truncate font-semibold">{item.name}</div>
        <div className="text-[10px] text-ink-muted">
          {item.duration_display || formatDurationHuman(item.duration_seconds)}
          {item.planned_load != null ? ` · ${item.planned_load}` : ''}
        </div>
      </div>
      <PlannedWorkoutHoverPreview
        open={Boolean(preview)}
        anchorRect={preview}
        workoutDoc={item.workout_doc}
        ftp={ftp}
        plannedLoad={item.planned_load}
        name={item.name}
      />
    </>
  )
}

function DayCell({
  dateIso,
  todayIso,
  dayData,
  onAdd,
  onMove,
  onDelete,
  navigate,
  ftp,
}) {
  const date = parseIso(dateIso)
  const isToday = dateIso === todayIso
  const planned = dayData?.planned || []
  const activities = dayData?.activities || []

  return (
    <div
      className={`flex h-full min-h-[110px] flex-col border-l border-gray-100 p-1.5 ${
        isToday ? 'bg-brand/5' : 'bg-white'
      }`}
      onDragOver={(e) => {
        e.preventDefault()
        e.dataTransfer.dropEffect = 'move'
      }}
      onDrop={(e) => {
        e.preventDefault()
        const id = e.dataTransfer.getData('text/planned-id')
        if (id) onMove(Number(id), dateIso)
      }}
    >
      <div className="mb-1 flex shrink-0 items-center justify-between">
        <span className={`text-xs font-semibold ${isToday ? 'text-brand' : 'text-ink-muted'}`}>
          {date.getDate()}
        </span>
        <button
          type="button"
          className="rounded p-0.5 text-ink-muted hover:bg-gray-100 hover:text-brand"
          title="Добавить"
          onClick={() => onAdd(dateIso)}
        >
          <span className="material-icons text-[16px]">add</span>
        </button>
      </div>
      <div className="flex flex-col gap-1">
        {planned.map((item) => (
          <PlannedChip
            key={`p-${item.id}`}
            item={item}
            ftp={ftp}
            onDelete={onDelete}
            navigate={navigate}
          />
        ))}
        {activities.map((item) => (
          <Link
            key={`a-${item.id}`}
            to={`/activities/${item.id}/`}
            className="rounded bg-gray-100 px-1.5 py-1 text-[11px] leading-snug text-ink hover:bg-gray-200"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="truncate font-medium">{item.title}</div>
            <div className="text-[10px] text-ink-muted">
              {item.duration_display}
              {item.tss != null ? ` · ${item.tss}` : ''}
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}

function AddMenu({ dateIso, onClose, onCreated }) {
  const navigate = useNavigate()
  const [tab, setTab] = useState('new')
  const [workouts, setWorkouts] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (tab !== 'library') return undefined
    let cancelled = false
    setLoading(true)
    workoutsApi
      .list()
      .then((data) => {
        if (!cancelled) setWorkouts(Array.isArray(data) ? data : data?.results || [])
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Ошибка')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [tab])

  async function pickWorkout(workoutId) {
    try {
      const created = await planApi.create({
        scheduled_on: dateIso,
        source_workout_id: workoutId,
      })
      onCreated?.(created)
      onClose()
    } catch (err) {
      setError(err.message || 'Не удалось добавить')
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/40 p-4 sm:items-center">
      <div className="w-full max-w-md rounded bg-white p-4 shadow-xl">
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-base font-bold">На {dateIso}</h2>
          <button type="button" className="btn-ghost px-2 py-1" onClick={onClose}>
            Закрыть
          </button>
        </div>
        <div className="mb-3 flex gap-2">
          <button
            type="button"
            className={`rounded px-3 py-1.5 text-sm font-semibold ${tab === 'new' ? 'bg-brand text-white' : 'bg-gray-100'}`}
            onClick={() => setTab('new')}
          >
            Новая
          </button>
          <button
            type="button"
            className={`rounded px-3 py-1.5 text-sm font-semibold ${tab === 'library' ? 'bg-brand text-white' : 'bg-gray-100'}`}
            onClick={() => setTab('library')}
          >
            Из библиотеки
          </button>
        </div>
        {error ? <p className="mb-2 text-sm text-red-600">{error}</p> : null}
        {tab === 'new' ? (
          <button
            type="button"
            className="btn-brand w-full"
            onClick={() => {
              onClose()
              navigate(`/plan/workouts/new/?date=${dateIso}`)
            }}
          >
            Создать тренировку
          </button>
        ) : loading ? (
          <p className="text-sm text-ink-muted">Загрузка…</p>
        ) : workouts.length === 0 ? (
          <p className="text-sm text-ink-muted">
            Библиотека пуста.{' '}
            <Link to="/workouts/" className="text-brand hover:underline">
              Открыть
            </Link>
          </p>
        ) : (
          <ul className="max-h-64 space-y-1 overflow-y-auto">
            {workouts.map((w) => (
              <li key={w.id}>
                <button
                  type="button"
                  className="flex w-full items-center justify-between rounded px-2 py-2 text-left text-sm hover:bg-gray-50"
                  onClick={() => pickWorkout(w.id)}
                >
                  <span className="font-medium">{w.name}</span>
                  <span className="text-xs text-ink-muted">
                    {formatDurationHuman(w.duration_seconds)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}

export default function PlanPage() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const ftp = user?.ftp || null
  const today = useMemo(() => {
    const d = new Date()
    d.setHours(0, 0, 0, 0)
    return d
  }, [])
  const todayIso = isoDate(today)

  const [range, setRange] = useState(() => {
    const mid = mondayOf(today)
    return {
      from: isoDate(addDays(mid, -7 * 8)),
      to: isoDate(addDays(mid, 7 * 12 + 6)),
    }
  })
  const [weeks, setWeeks] = useState([])
  const [loading, setLoading] = useState(true)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [syncMsg, setSyncMsg] = useState('')
  const [error, setError] = useState('')
  const [addDate, setAddDate] = useState(null)
  const todayRef = useRef(null)
  const didScroll = useRef(false)
  const loadingMore = useRef(false)

  const load = useCallback(async (from, to, { append, prepend } = {}) => {
    const data = await planApi.calendar({ from, to })
    setWeeks((prev) => {
      if (append) {
        const seen = new Set(prev.map((w) => w.week_start))
        return [...prev, ...data.weeks.filter((w) => !seen.has(w.week_start))]
      }
      if (prepend) {
        const seen = new Set(prev.map((w) => w.week_start))
        return [...data.weeks.filter((w) => !seen.has(w.week_start)), ...prev]
      }
      return data.weeks
    })
    return data
  }, [])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    load(range.from, range.to)
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Не удалось загрузить план')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
    // initial + explicit range changes via loadMore
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    if (loading || didScroll.current) return
    if (todayRef.current) {
      todayRef.current.scrollIntoView({ block: 'center' })
      didScroll.current = true
    }
  }, [loading, weeks])

  async function loadMore(direction) {
    if (loadingMore.current || !weeks.length) return
    loadingMore.current = true
    try {
      if (direction === 'past') {
        const first = parseIso(weeks[0].week_start)
        const newFrom = isoDate(addDays(first, -7 * 8))
        const newTo = isoDate(addDays(first, -1))
        await load(newFrom, newTo, { prepend: true })
        setRange((r) => ({ ...r, from: newFrom }))
      } else {
        const last = parseIso(weeks[weeks.length - 1].week_end)
        const newFrom = isoDate(addDays(last, 1))
        const newTo = isoDate(addDays(last, 7 * 8))
        await load(newFrom, newTo, { append: true })
        setRange((r) => ({ ...r, to: newTo }))
      }
    } catch (err) {
      setError(err.message || 'Ошибка подгрузки')
    } finally {
      loadingMore.current = false
    }
  }

  async function handleMove(plannedId, dateIso) {
    try {
      await planApi.update(plannedId, { scheduled_on: dateIso })
      await load(range.from, range.to)
    } catch (err) {
      setError(err.message || 'Не удалось перенести')
    }
  }

  function requestDelete(item) {
    setDeleteTarget(item)
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await planApi.remove(deleteTarget.id)
      setDeleteTarget(null)
      await load(range.from, range.to)
    } catch (err) {
      setError(err.message || 'Не удалось удалить')
    } finally {
      setDeleting(false)
    }
  }

  async function waitForSyncTask(taskId) {
    const started = Date.now()
    const maxMs = 11 * 60 * 1000
    while (Date.now() - started < maxMs) {
      const status = await planApi.syncIntervalsStatus(taskId)
      if (status?.status === 'success') return status.result || {}
      if (status?.status === 'failure') {
        throw new Error(status.error || 'Не удалось синхронизировать с Intervals')
      }
      await new Promise((resolve) => setTimeout(resolve, 1500))
    }
    throw new Error('Синхронизация занимает слишком много времени')
  }

  async function syncIntervals() {
    setSyncing(true)
    setSyncMsg('')
    setError('')
    try {
      let taskId
      try {
        const queued = await planApi.syncIntervals({
          from: range.from,
          to: range.to,
        })
        taskId = queued?.task_id
      } catch (err) {
        if (err.status === 409 && err.data?.task_id) {
          taskId = err.data.task_id
        } else {
          throw err
        }
      }
      if (!taskId) throw new Error('Не удалось запустить синхронизацию')

      const result = await waitForSyncTask(taskId)
      const pulled = result?.pull || {}
      const pushed = result?.push || {}
      const deduped = pulled.deduped ? `, без дублей −${pulled.deduped}` : ''
      setSyncMsg(
        `Intervals: ↓ ${pulled.created || 0} новых / ${pulled.updated || 0} обновлено${deduped}; ↑ ${pushed.updated || 0} обновлено / ${pushed.created || 0} создано`,
      )
      await load(range.from, range.to)
    } catch (err) {
      setError(err.message || 'Не удалось синхронизировать с Intervals')
    } finally {
      setSyncing(false)
    }
  }

  const monthHeaders = useMemo(() => {
    const map = new Map()
    for (const week of weeks) {
      const start = parseIso(week.week_start)
      const key = `${start.getFullYear()}-${start.getMonth()}`
      if (!map.has(key)) {
        map.set(key, {
          key,
          label: `${MONTH_TITLE[start.getMonth()]} ${start.getFullYear()}`,
          weekStart: week.week_start,
        })
      }
    }
    return map
  }, [weeks])

  if (loading && !weeks.length) {
    return (
      <PageContainer variant="calendar" className="py-6">
        <ProfileSkeleton />
      </PageContainer>
    )
  }

  return (
    <PageContainer variant="calendar" className="py-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-ink-muted">
          План по неделям · факт из занятий по дате
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {user?.intervals_connected ? (
            <button
              type="button"
              className="btn-ghost px-3 py-1.5 text-sm"
              disabled={syncing}
              onClick={syncIntervals}
              title="Загрузить из Intervals и выгрузить туда"
            >
              <span className="material-icons text-[18px] leading-none">sync</span>
              {syncing ? 'Синхронизация…' : 'Intervals'}
            </button>
          ) : (
            <Link to="/settings/" className="btn-ghost px-3 py-1.5 text-sm text-ink-muted">
              Подключить Intervals
            </Link>
          )}
          <Link to="/workouts/" className="btn-ghost px-3 py-1.5 text-sm">
            Библиотека
          </Link>
        </div>
      </div>

      {error ? <p className="mb-3 text-sm text-red-600">{error}</p> : null}
      {syncMsg ? <p className="mb-3 text-sm text-ink-muted">{syncMsg}</p> : null}

      <div className="mb-2 flex justify-center">
        <button type="button" className="btn-ghost text-xs" onClick={() => loadMore('past')}>
          ↑ Более ранние недели
        </button>
      </div>

      <div className="overflow-x-auto rounded border border-gray-200 bg-white shadow-card">
        <div className="min-w-[720px]">
          <div className="sticky top-0 z-10 grid grid-cols-[7.5rem_repeat(7,minmax(0,1fr))] border-b border-gray-200 bg-gray-50 text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
            <div className="px-2 py-2">Нед.</div>
            {WEEKDAYS.map((d) => (
              <div key={d} className="border-l border-gray-200 px-2 py-2 text-center">
                {d}
              </div>
            ))}
          </div>

          {weeks.map((week) => {
            const start = parseIso(week.week_start)
            const monthKey = `${start.getFullYear()}-${start.getMonth()}`
            const monthMeta = monthHeaders.get(monthKey)
            const showMonth = monthMeta && monthMeta.weekStart === week.week_start
            const isCurrentWeek =
              week.week_start <= todayIso && todayIso <= week.week_end

            return (
              <div key={week.week_start} ref={isCurrentWeek ? todayRef : null}>
                {showMonth ? (
                  <div className="sticky top-[34px] z-[9] border-b border-gray-100 bg-white/95 px-3 py-1.5 text-sm font-bold backdrop-blur">
                    {monthMeta.label}
                  </div>
                ) : null}
                <div className="grid grid-cols-[7.5rem_repeat(7,minmax(0,1fr))] items-stretch border-b border-gray-100 [grid-auto-rows:minmax(110px,auto)]">
                  <div className="flex h-full flex-col gap-2 border-r border-gray-100 bg-gray-50/80 p-2">
                    <div>
                      <div className="text-sm font-bold text-ink">W{week.week_number}</div>
                      <div className="text-[10px] leading-tight text-ink-muted">
                        {weekRangeLabel(week.week_start, week.week_end)}
                      </div>
                    </div>
                    <ProgressBar
                      label="Время"
                      actual={week.actual?.duration_seconds}
                      planned={week.planned?.duration_seconds}
                      unit={formatDurationHuman}
                    />
                    <ProgressBar
                      label="Нагрузка"
                      actual={week.actual?.load}
                      planned={week.planned?.load}
                      unit={(v) => (v == null || v === 0 ? '—' : String(Math.round(v)))}
                    />
                  </div>
                  {Array.from({ length: 7 }, (_, i) => {
                    const day = isoDate(addDays(start, i))
                    return (
                      <DayCell
                        key={day}
                        dateIso={day}
                        todayIso={todayIso}
                        dayData={week.days?.[day]}
                        onAdd={setAddDate}
                        onMove={handleMove}
                        onDelete={requestDelete}
                        navigate={navigate}
                        ftp={ftp}
                      />
                    )
                  })}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="mt-2 flex justify-center">
        <button type="button" className="btn-ghost text-xs" onClick={() => loadMore('future')}>
          ↓ Более поздние недели
        </button>
      </div>

      {addDate ? (
        <AddMenu
          dateIso={addDate}
          onClose={() => setAddDate(null)}
          onCreated={async () => {
            await load(range.from, range.to)
          }}
        />
      ) : null}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title="Удалить тренировку?"
        message={
          deleteTarget
            ? `«${deleteTarget.name}» будет удалена из плана.`
            : ''
        }
        busy={deleting}
        onCancel={() => {
          if (!deleting) setDeleteTarget(null)
        }}
        onConfirm={confirmDelete}
      />
    </PageContainer>
  )
}
