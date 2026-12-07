import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { planApi, workoutsApi } from '../api/endpoints'
import ConfirmModal from '../components/ConfirmModal'
import PageContainer from '../components/PageContainer'
import WorkoutNameAutocomplete from '../components/WorkoutNameAutocomplete'
import WorkoutVisualEditor, {
  appendPreset,
  applyExpandedStepChange,
} from '../components/WorkoutVisualEditor'
import { useAuth } from '../hooks/AuthContext'
import {
  formatDurationHuman,
  parseAndEstimate,
  serializeWorkoutDoc,
} from '../lib/intervalsSyntax'
import { ProfileSkeleton } from '../components/skeletons'

const EMPTY_DESCRIPTION = ''
const SAMPLE_DESCRIPTION =
  'Warmup\n- 10m ramp 50%-75%\n\nMain Set 3x\n- 4m 95%\n- 2m 50%\n\nCooldown\n- 10m 60%\n'

const DOWNLOAD_FORMATS = [
  ['zwo', 'ZWO (Zwift)'],
  ['mrc', 'MRC (% FTP)'],
  ['erg', 'ERG (ватты)'],
  ['fit', 'FIT'],
]

function messageFromDownloadError(data) {
  if (!data) return 'Не удалось скачать'
  if (typeof data === 'string') return data
  if (typeof data.detail === 'string') return data.detail
  if (Array.isArray(data.detail)) return data.detail.join(', ')
  if (Array.isArray(data.description)) return data.description.join(', ')
  if (Array.isArray(data.non_field_errors)) return data.non_field_errors.join(', ')
  return 'Не удалось скачать'
}

function filenameFromDisposition(header, fallback) {
  if (!header) return fallback
  const star = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (star) {
    try {
      return decodeURIComponent(star[1])
    } catch {
      return star[1]
    }
  }
  const plain = /filename="([^"]+)"/i.exec(header) || /filename=([^;]+)/i.exec(header)
  return plain ? plain[1].trim() : fallback
}

/**
 * mode: 'library' | 'planned' | 'planned-new'
 */
export default function WorkoutEditorPage({ mode }) {
  const { id } = useParams()
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const { user } = useAuth()
  const ftp = user?.ftp || null
  const maxHr = user?.max_heart_rate || null
  const powerZones = user?.power_zones || []
  const hrZones = user?.hr_zones || []
  // /workouts/new/ and /plan/workouts/new/ have no :id param
  const isCreate = mode === 'planned-new' || !id || id === 'new'

  const [name, setName] = useState(isCreate ? '' : 'Тренировка')
  const [description, setDescription] = useState(isCreate ? EMPTY_DESCRIPTION : SAMPLE_DESCRIPTION)
  const [scheduledOn, setScheduledOn] = useState(
    searchParams.get('date') || new Date().toISOString().slice(0, 10),
  )
  const [selectedIndex, setSelectedIndex] = useState(null)
  const [loading, setLoading] = useState(!isCreate)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [parseError, setParseError] = useState('')
  const [suggestHint, setSuggestHint] = useState('')
  const [suggestExamples, setSuggestExamples] = useState([])
  const [libraryNames, setLibraryNames] = useState([])
  const [suggestion, setSuggestion] = useState(null)
  const [suggestDismissedKey, setSuggestDismissedKey] = useState(null)
  const [previewDoc, setPreviewDoc] = useState(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [downloadOpen, setDownloadOpen] = useState(false)
  const [downloading, setDownloading] = useState(false)
  const downloadRef = useRef(null)
  const appliedSuggestKey = useRef(null)
  const previewCache = useRef(new Map())

  const parsed = useMemo(() => {
    try {
      const result = parseAndEstimate(description, ftp)
      return { ok: true, ...result }
    } catch (err) {
      return { ok: false, message: err.message || 'Ошибка разбора' }
    }
  }, [description, ftp])

  useEffect(() => {
    if (parsed.ok) setParseError('')
    else setParseError(parsed.message)
  }, [parsed])

  useEffect(() => {
    if (!downloadOpen) return undefined
    function onPointer(event) {
      if (downloadRef.current && !downloadRef.current.contains(event.target)) {
        setDownloadOpen(false)
      }
    }
    function onKey(event) {
      if (event.key === 'Escape') setDownloadOpen(false)
    }
    document.addEventListener('mousedown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [downloadOpen])

  useEffect(() => {
    let cancelled = false
    Promise.all([
      workoutsApi.suggest(''),
      workoutsApi.list().catch(() => []),
    ])
      .then(([suggestData, workoutData]) => {
        if (cancelled) return
        setSuggestHint(suggestData.hint || '')
        setSuggestExamples(Array.isArray(suggestData.examples) ? suggestData.examples : [])
        const list = Array.isArray(workoutData) ? workoutData : workoutData?.results || []
        setLibraryNames(list.map((w) => w.name).filter(Boolean))
      })
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!isCreate) return undefined
    const trimmed = name.trim()
    if (!trimmed || trimmed.toLowerCase() === 'тренировка') {
      setSuggestion(null)
      return undefined
    }
    let cancelled = false
    const timer = window.setTimeout(() => {
      workoutsApi
        .suggest(trimmed)
        .then((data) => {
          if (cancelled) return
          if (data.hint) setSuggestHint(data.hint)
          if (Array.isArray(data.examples)) setSuggestExamples(data.examples)
          if (data.matched) {
            suggestPayloadCache.current.set(trimmed, data)
            if (data.key) suggestPayloadCache.current.set(data.key, data)
            if (data.workout_doc) previewCache.current.set(trimmed, data.workout_doc)
          }
          if (data.matched && data.key !== suggestDismissedKey) {
            setSuggestion(data)
          } else {
            setSuggestion(null)
          }
        })
        .catch(() => {
          if (!cancelled) setSuggestion(null)
        })
    }, 280)
    return () => {
      cancelled = true
      window.clearTimeout(timer)
    }
  }, [name, isCreate, suggestDismissedKey])

  useEffect(() => {
    if (isCreate) {
      setLoading(false)
      setError('')
      return undefined
    }
    let cancelled = false
    setLoading(true)
    const load = mode === 'library' ? workoutsApi.get(id) : planApi.get(id)
    load
      .then((data) => {
        if (cancelled) return
        setName(data.name || 'Тренировка')
        setDescription(data.description || '')
        if (data.scheduled_on) setScheduledOn(data.scheduled_on)
      })
      .catch((err) => {
        if (!cancelled) setError(err.message || 'Не удалось загрузить')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [mode, id, isCreate])

  const metrics = parsed.ok
    ? { duration_seconds: parsed.duration_seconds, planned_load: parsed.planned_load }
    : { duration_seconds: 0, planned_load: null }

  function setDoc(nextDoc) {
    setDescription(serializeWorkoutDoc(nextDoc))
  }

  const previewReqId = useRef(0)
  const suggestPayloadCache = useRef(new Map())

  const applySuggestion = useCallback((data, { keepName } = {}) => {
    if (!data?.description) return
    setDescription(data.description)
    if (!keepName && data.title) {
      setName((prev) => {
        const trimmed = prev.trim()
        if (!trimmed || trimmed.toLowerCase() === 'тренировка') return data.title
        return prev
      })
    }
    appliedSuggestKey.current = data.key
    setSuggestion(null)
    setSuggestDismissedKey(data.key)
    setSelectedIndex(null)
    setPreviewDoc(null)
  }, [])

  const handleAutocompleteHighlight = useCallback((opt) => {
    const reqId = ++previewReqId.current
    if (!opt || opt.kind === 'library') {
      setPreviewDoc(null)
      return
    }
    const key = opt.value
    const cachedPayload = suggestPayloadCache.current.get(key)
    if (cachedPayload?.workout_doc) {
      previewCache.current.set(key, cachedPayload.workout_doc)
      setPreviewDoc(cachedPayload.workout_doc)
      return
    }
    const cachedDoc = previewCache.current.get(key)
    if (cachedDoc) {
      setPreviewDoc(cachedDoc)
      return
    }
    workoutsApi
      .suggest(key)
      .then((data) => {
        if (reqId !== previewReqId.current) return
        if (!data?.matched || !data.workout_doc) {
          setPreviewDoc(null)
          return
        }
        suggestPayloadCache.current.set(key, data)
        previewCache.current.set(key, data.workout_doc)
        setPreviewDoc(data.workout_doc)
      })
      .catch(() => {
        if (reqId === previewReqId.current) setPreviewDoc(null)
      })
  }, [])

  const handleAutocompleteSelect = useCallback((opt) => {
    if (!opt || opt.kind === 'library') {
      setPreviewDoc(null)
      return
    }
    const key = opt.value
    const cached = suggestPayloadCache.current.get(key)
    if (cached?.matched && cached.description) {
      applySuggestion(cached, { keepName: true })
      return
    }
    workoutsApi
      .suggest(key)
      .then((data) => {
        if (!data?.matched || !data.description) return
        suggestPayloadCache.current.set(key, data)
        if (data.workout_doc) previewCache.current.set(key, data.workout_doc)
        applySuggestion(data, { keepName: true })
      })
      .catch(() => {})
  }, [applySuggestion])

  function dismissSuggestion() {
    if (suggestion?.key) setSuggestDismissedKey(suggestion.key)
    setSuggestion(null)
  }

  async function handleSave(e) {
    e.preventDefault()
    if (!parsed.ok) {
      setError(parsed.message)
      return
    }
    setSaving(true)
    setError('')
    const body = {
      name: name.trim() || 'Тренировка',
      description,
    }
    try {
      if (mode === 'library') {
        if (isCreate) {
          const folderParam = searchParams.get('folder')
          const created = await workoutsApi.create({
            ...body,
            folder: folderParam ? Number(folderParam) : null,
          })
          navigate(`/workouts/${created.id}/`, { replace: true })
        } else {
          await workoutsApi.update(id, body)
        }
      } else if (isCreate) {
        const created = await planApi.create({
          ...body,
          scheduled_on: scheduledOn,
        })
        navigate(`/plan/workouts/${created.id}/`, { replace: true })
      } else {
        await planApi.update(id, {
          ...body,
          scheduled_on: scheduledOn,
        })
      }
    } catch (err) {
      setError(err.message || 'Не удалось сохранить')
    } finally {
      setSaving(false)
    }
  }

  const hasSteps = parsed.ok && (parsed.workout_doc?.sections || []).some(
    (section) => (section.steps || []).length > 0,
  )

  async function downloadWorkout(fmt) {
    if (!parsed.ok || !hasSteps || downloading) return
    setDownloadOpen(false)
    setDownloading(true)
    setError('')
    try {
      const res = await workoutsApi.download({
        format: fmt,
        name: name.trim() || 'Тренировка',
        description,
      })
      if (!res.ok) {
        let message = 'Не удалось скачать'
        try {
          message = messageFromDownloadError(await res.json())
        } catch {
          message = 'Не удалось скачать'
        }
        setError(message)
        return
      }
      const blob = await res.blob()
      const filename = filenameFromDisposition(
        res.headers.get('Content-Disposition'),
        `workout.${fmt}`,
      )
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err.message || 'Не удалось скачать')
    } finally {
      setDownloading(false)
    }
  }

  async function confirmDelete() {
    if (isCreate) return
    setDeleting(true)
    try {
      if (mode === 'library') {
        await workoutsApi.remove(id)
        navigate('/workouts/')
      } else {
        await planApi.remove(id)
        navigate('/plan/')
      }
    } catch (err) {
      setError(err.message || 'Не удалось удалить')
      setDeleting(false)
      setDeleteOpen(false)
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
    <PageContainer variant="calendar" className="py-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <Link to={mode === 'library' ? '/workouts/' : '/plan/'} className="text-brand hover:underline">
            ← Назад
          </Link>
          <span className="text-ink-muted">
            {formatDurationHuman(metrics.duration_seconds)}
            {metrics.planned_load != null ? ` · нагрузка ${metrics.planned_load}` : ''}
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <div className="relative" ref={downloadRef}>
            <button
              type="button"
              className="btn-ghost"
              aria-haspopup="menu"
              aria-expanded={downloadOpen}
              aria-label="Скачать тренировку"
              disabled={!hasSteps || downloading}
              onClick={() => setDownloadOpen((open) => !open)}
            >
              <span className="material-icons text-[18px] leading-none" aria-hidden="true">
                download
              </span>
              {downloading ? 'Скачивание…' : 'Скачать'}
            </button>
            {downloadOpen ? (
              <div
                className="absolute right-0 z-20 mt-1 w-52 overflow-hidden rounded border border-gray-200 bg-white py-1 shadow-card"
                role="menu"
              >
                {DOWNLOAD_FORMATS.map(([fmt, label]) => (
                  <button
                    key={fmt}
                    type="button"
                    className="block w-full px-4 py-2 text-left text-sm font-medium text-ink hover:bg-gray-50"
                    role="menuitem"
                    onClick={() => downloadWorkout(fmt)}
                  >
                    {label}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          {!isCreate ? (
            <button
              type="button"
              className="rounded p-1.5 text-ink-muted hover:bg-red-50 hover:text-red-600"
              title="Удалить"
              aria-label="Удалить тренировку"
              onClick={() => setDeleteOpen(true)}
            >
              <span className="material-icons text-[22px] leading-none">delete</span>
            </button>
          ) : null}
          <button type="button" className="btn-brand" disabled={saving} onClick={handleSave}>
            {saving ? 'Сохранение…' : 'Сохранить'}
          </button>
        </div>
      </div>

      {error ? <p className="mb-3 text-sm text-red-600">{error}</p> : null}

      <form className="space-y-4" onSubmit={handleSave}>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block">
            <span className="field-label">Название</span>
            <WorkoutNameAutocomplete
              value={name}
              examples={suggestExamples}
              libraryNames={libraryNames}
              hint={
                isCreate
                  ? suggestHint ||
                    'Введите шаблон вроде 5×5 и выберите вариант — заполним структуру'
                  : ''
              }
              fillSuggestion={suggestion}
              onAcceptFill={(data) => applySuggestion(data)}
              onDismissFill={dismissSuggestion}
              onChange={(next) => {
                setName(next)
                setSuggestDismissedKey(null)
              }}
              onHighlightChange={handleAutocompleteHighlight}
              onSelectOption={handleAutocompleteSelect}
            />
          </label>
          {mode !== 'library' ? (
            <label className="block">
              <span className="field-label">Дата</span>
              <input
                type="date"
                className="field-input"
                value={scheduledOn}
                onChange={(e) => setScheduledOn(e.target.value)}
              />
            </label>
          ) : null}
        </div>

        <div>
          <div className="mb-2 flex flex-wrap gap-2">
            {[
              ['warmup', 'Разминка'],
              ['steady', 'Steady'],
              ['intervals', 'Интервалы'],
              ['cooldown', 'Заминка'],
              ['freeride', 'Freeride'],
            ].map(([key, label]) => (
              <button
                key={key}
                type="button"
                className="btn-ghost px-2 py-1 text-xs"
                onClick={() => {
                  if (!parsed.ok) return
                  setDoc(appendPreset(parsed.workout_doc, key, { ftp }))
                }}
              >
                + {label}
              </button>
            ))}
          </div>
          <WorkoutVisualEditor
            doc={parsed.ok ? parsed.workout_doc : { version: 1, sections: [] }}
            previewDoc={previewDoc}
            ftp={ftp}
            maxHr={maxHr}
            powerZones={powerZones}
            hrZones={hrZones}
            selectedIndex={selectedIndex}
            onSelectIndex={setSelectedIndex}
            onChangeSelected={(index, nextStep) => {
              if (!parsed.ok) return
              setDoc(applyExpandedStepChange(parsed.workout_doc, index, nextStep))
            }}
          />
        </div>

        <label className="block">
          <span className="field-label">Текст (синтаксис Intervals)</span>
          <textarea
            className="field-input min-h-[220px] font-mono text-xs leading-relaxed"
            value={description}
            placeholder={'Warmup\n- 10m ramp 50%-75%\n\nMain Set 5x\n- 5m 100%\n- 5m 50%\n\nCooldown\n- 10m ramp 60%-40%'}
            onChange={(e) => setDescription(e.target.value)}
            spellCheck={false}
          />
          {parseError ? <p className="mt-1 text-xs text-red-600">{parseError}</p> : null}
        </label>
      </form>

      <ConfirmModal
        open={deleteOpen}
        title="Удалить тренировку?"
        message={
          mode === 'library'
            ? `«${name.trim() || 'Тренировка'}» будет удалена из библиотеки.`
            : `«${name.trim() || 'Тренировка'}» будет удалена из плана.`
        }
        busy={deleting}
        onCancel={() => {
          if (!deleting) setDeleteOpen(false)
        }}
        onConfirm={confirmDelete}
      />
    </PageContainer>
  )
}
