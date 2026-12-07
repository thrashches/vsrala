import { useCallback, useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { planApi, workoutsApi } from '../api/endpoints'
import ConfirmModal from '../components/ConfirmModal'
import PageContainer from '../components/PageContainer'
import { formatDurationHuman } from '../lib/intervalsSyntax'
import { ProfileSkeleton } from '../components/skeletons'

function buildFolderTree(folders) {
  const byParent = new Map()
  for (const f of folders) {
    const key = f.parent == null ? 'root' : String(f.parent)
    if (!byParent.has(key)) byParent.set(key, [])
    byParent.get(key).push(f)
  }
  for (const list of byParent.values()) {
    list.sort((a, b) => (a.sort_order - b.sort_order) || a.name.localeCompare(b.name))
  }
  return byParent
}

export default function WorkoutsLibraryPage() {
  const navigate = useNavigate()
  const [folders, setFolders] = useState([])
  const [workouts, setWorkouts] = useState([])
  const [folderId, setFolderId] = useState(null) // null = root
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [scheduleId, setScheduleId] = useState(null)
  const [scheduleDate, setScheduleDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const tree = useMemo(() => buildFolderTree(folders), [folders])
  const currentFolders = tree.get(folderId == null ? 'root' : String(folderId)) || []

  const breadcrumb = useMemo(() => {
    if (folderId == null) return []
    const byId = new Map(folders.map((f) => [f.id, f]))
    const chain = []
    let cur = byId.get(folderId)
    while (cur) {
      chain.unshift(cur)
      cur = cur.parent != null ? byId.get(cur.parent) : null
    }
    return chain
  }, [folders, folderId])

  const reload = useCallback(async () => {
    const [folderData, workoutData] = await Promise.all([
      workoutsApi.folders.list(),
      workoutsApi.list(
        folderId == null ? { folder: 'root' } : { folder: folderId },
      ),
    ])
    setFolders(Array.isArray(folderData) ? folderData : folderData?.results || [])
    setWorkouts(Array.isArray(workoutData) ? workoutData : workoutData?.results || [])
  }, [folderId])

  useEffect(() => {
    let cancelled = false
    setLoading(true)
    reload()
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Не удалось загрузить библиотеку')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [reload])

  async function createFolder() {
    const name = window.prompt('Название папки')
    if (!name?.trim()) return
    try {
      await workoutsApi.folders.create({
        name: name.trim(),
        parent: folderId,
      })
      await reload()
    } catch (err) {
      setError(err.message || 'Не удалось создать папку')
    }
  }

  async function renameFolder(folder) {
    const name = window.prompt('Новое название', folder.name)
    if (!name?.trim() || name.trim() === folder.name) return
    try {
      await workoutsApi.folders.update(folder.id, { name: name.trim() })
      await reload()
    } catch (err) {
      setError(err.message || 'Не удалось переименовать')
    }
  }

  function requestRemoveFolder(folder) {
    setDeleteTarget({ kind: 'folder', item: folder })
  }

  function requestRemoveWorkout(workout) {
    setDeleteTarget({ kind: 'workout', item: workout })
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      if (deleteTarget.kind === 'folder') {
        const folder = deleteTarget.item
        await workoutsApi.folders.remove(folder.id)
        if (folderId === folder.id) setFolderId(folder.parent)
      } else {
        await workoutsApi.remove(deleteTarget.item.id)
      }
      setDeleteTarget(null)
      await reload()
    } catch (err) {
      setError(
        err.message ||
          (deleteTarget.kind === 'folder' ? 'Не удалось удалить папку' : 'Не удалось удалить'),
      )
    } finally {
      setDeleting(false)
    }
  }

  async function scheduleWorkout() {
    if (!scheduleId) return
    try {
      await planApi.create({
        scheduled_on: scheduleDate,
        source_workout_id: scheduleId,
      })
      setScheduleId(null)
      navigate('/plan/')
    } catch (err) {
      setError(err.message || 'Не удалось поставить в план')
    }
  }

  if (loading) {
    return (
      <PageContainer className="py-6">
        <ProfileSkeleton />
      </PageContainer>
    )
  }

  return (
    <PageContainer className="py-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <Link to="/plan/" className="text-sm text-brand hover:underline">
            ← К плану
          </Link>
          <h1 className="mt-1 text-xl font-bold">Библиотека тренировок</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-ghost" onClick={createFolder}>
            Папка
          </button>
          <Link
            to={folderId != null ? `/workouts/new/?folder=${folderId}` : '/workouts/new/'}
            className="btn-brand"
          >
            Новая тренировка
          </Link>
        </div>
      </div>

      {error ? <p className="mb-3 text-sm text-red-600">{error}</p> : null}

      <nav className="mb-3 flex flex-wrap items-center gap-1 text-sm">
        <button
          type="button"
          className={`rounded px-2 py-1 ${folderId == null ? 'bg-gray-100 font-semibold' : 'hover:bg-gray-50'}`}
          onClick={() => setFolderId(null)}
        >
          Корень
        </button>
        {breadcrumb.map((f) => (
          <span key={f.id} className="flex items-center gap-1">
            <span className="text-ink-muted">/</span>
            <button
              type="button"
              className={`rounded px-2 py-1 ${folderId === f.id ? 'bg-gray-100 font-semibold' : 'hover:bg-gray-50'}`}
              onClick={() => setFolderId(f.id)}
            >
              {f.name}
            </button>
          </span>
        ))}
      </nav>

      <div className="space-y-2">
        {currentFolders.map((folder) => (
          <div
            key={`f-${folder.id}`}
            className="flex items-center justify-between rounded border border-gray-200 bg-white px-3 py-2 shadow-card"
          >
            <button
              type="button"
              className="flex items-center gap-2 text-left font-semibold"
              onClick={() => setFolderId(folder.id)}
            >
              <span className="material-icons text-ink-muted">folder</span>
              {folder.name}
            </button>
            <div className="flex gap-1">
              <button type="button" className="btn-ghost px-2 py-1 text-xs" onClick={() => renameFolder(folder)}>
                Переименовать
              </button>
              <button type="button" className="btn-ghost px-2 py-1 text-xs text-red-600" onClick={() => requestRemoveFolder(folder)}>
                Удалить
              </button>
            </div>
          </div>
        ))}

        {workouts.map((workout) => (
          <div
            key={`w-${workout.id}`}
            className="relative rounded border border-gray-200 bg-white py-2 pl-3 pr-16 shadow-card"
          >
            <div className="absolute right-1.5 top-1.5 flex gap-0.5">
              <button
                type="button"
                className="rounded p-1 text-ink-muted hover:bg-gray-100 hover:text-brand"
                title="В план"
                aria-label="Поставить в план"
                onClick={() => setScheduleId(workout.id)}
              >
                <span className="material-icons text-[18px] leading-none">event</span>
              </button>
              <Link
                to={`/workouts/${workout.id}/`}
                className="rounded p-1 text-ink-muted hover:bg-gray-100 hover:text-brand"
                title="Редактировать"
                aria-label="Редактировать"
              >
                <span className="material-icons text-[18px] leading-none">edit</span>
              </Link>
              <button
                type="button"
                className="rounded p-1 text-ink-muted hover:bg-red-50 hover:text-red-600"
                title="Удалить"
                aria-label="Удалить"
                onClick={() => requestRemoveWorkout(workout)}
              >
                <span className="material-icons text-[18px] leading-none">delete</span>
              </button>
            </div>
            <Link to={`/workouts/${workout.id}/`} className="font-semibold hover:text-brand">
              {workout.name}
            </Link>
            <div className="text-xs text-ink-muted">
              {formatDurationHuman(workout.duration_seconds)}
              {workout.planned_load != null ? ` · нагрузка ${workout.planned_load}` : ''}
            </div>
          </div>
        ))}

        {!currentFolders.length && !workouts.length ? (
          <p className="rounded border border-dashed border-gray-300 px-4 py-8 text-center text-sm text-ink-muted">
            Здесь пока пусто. Создайте тренировку или папку.
          </p>
        ) : null}
      </div>

      {scheduleId ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-sm rounded bg-white p-4 shadow-xl">
            <h2 className="mb-3 text-base font-bold">Поставить в план</h2>
            <label className="mb-3 block">
              <span className="field-label">Дата</span>
              <input
                type="date"
                className="field-input"
                value={scheduleDate}
                onChange={(e) => setScheduleDate(e.target.value)}
              />
            </label>
            <div className="flex justify-end gap-2">
              <button type="button" className="btn-ghost" onClick={() => setScheduleId(null)}>
                Отмена
              </button>
              <button type="button" className="btn-brand" onClick={scheduleWorkout}>
                Добавить
              </button>
            </div>
          </div>
        </div>
      ) : null}

      <ConfirmModal
        open={Boolean(deleteTarget)}
        title={deleteTarget?.kind === 'folder' ? 'Удалить папку?' : 'Удалить тренировку?'}
        message={
          deleteTarget?.kind === 'folder'
            ? `«${deleteTarget.item.name}» будет удалена. Тренировки из неё останутся в корне.`
            : deleteTarget
              ? `«${deleteTarget.item.name}» будет удалена из библиотеки.`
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
