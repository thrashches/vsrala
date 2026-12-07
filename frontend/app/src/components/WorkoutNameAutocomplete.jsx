import { useEffect, useId, useMemo, useRef, useState } from 'react'

function normalize(text) {
  return String(text || '')
    .toLowerCase()
    .replace(/[×х]/g, 'x')
    .replace(/\s+/g, ' ')
    .trim()
}

function completionSuffix(value, candidate) {
  const typed = String(value || '')
  const full = String(candidate || '')
  if (!full) return ''
  const typedN = normalize(typed)
  const fullN = normalize(full)
  if (!typedN) return full
  if (!fullN.startsWith(typedN)) return ''
  // Keep visible casing from candidate for the untyped part.
  let i = 0
  let j = 0
  while (i < typed.length && j < full.length) {
    const a = typed[i]
    const b = full[j]
    if (normalize(a) === normalize(b)) {
      i += 1
      j += 1
      continue
    }
    // typed may use ascii x while candidate uses ×
    if (/[x×х]/i.test(a) && /[x×х]/i.test(b)) {
      i += 1
      j += 1
      continue
    }
    break
  }
  if (i < typed.length) return ''
  return full.slice(j)
}

/**
 * Autocomplete for workout title: preset catalog + user's library names.
 * Choosing a preset option (click / Enter) asks the parent to fill the workout.
 */
export default function WorkoutNameAutocomplete({
  value,
  onChange,
  examples = [],
  libraryNames = [],
  placeholder = 'Например: 5x5 или 6x3',
  disabled = false,
  onHighlightChange,
  onSelectOption,
  fillSuggestion = null,
  onAcceptFill,
  onDismissFill,
  hint = '',
}) {
  const listId = useId()
  const rootRef = useRef(null)
  const [open, setOpen] = useState(false)
  const [highlight, setHighlight] = useState(0)

  const options = useMemo(() => {
    const presetOpts = (examples || []).map((ex) => ({
      id: `preset:${ex.example}`,
      value: ex.example,
      label: ex.title || ex.example,
      hint: ex.blurb || 'Типовые интервалы',
      kind: 'preset',
    }))
    const seen = new Set(presetOpts.map((o) => normalize(o.value)))
    const libraryOpts = []
    for (const name of libraryNames || []) {
      const key = normalize(name)
      if (!key || seen.has(key)) continue
      seen.add(key)
      libraryOpts.push({
        id: `lib:${name}`,
        value: name,
        label: name,
        hint: 'Из библиотеки',
        kind: 'library',
      })
    }
    return [...presetOpts, ...libraryOpts]
  }, [examples, libraryNames])

  const filtered = useMemo(() => {
    const q = normalize(value)
    if (!q) return options.slice(0, 12)
    return options
      .filter((opt) => {
        const hay = `${normalize(opt.value)} ${normalize(opt.label)} ${normalize(opt.hint)}`
        return hay.includes(q)
      })
      .slice(0, 12)
  }, [options, value])

  const activeOpt = open && filtered.length ? filtered[highlight] || filtered[0] : null
  const ghostFromOption = activeOpt ? completionSuffix(value, activeOpt.value) : ''
  const fillTitle = fillSuggestion?.title || fillSuggestion?.key || ''
  const ghostFromFill =
    !ghostFromOption && fillSuggestion ? completionSuffix(value, fillTitle) : ''
  const ghostSuffix = ghostFromOption || ghostFromFill
  const canFill = Boolean(fillSuggestion?.matched && fillSuggestion?.description)

  useEffect(() => {
    setHighlight(0)
  }, [value, open])

  useEffect(() => {
    function onDocClick(e) {
      if (!rootRef.current?.contains(e.target)) {
        setOpen(false)
        onHighlightChange?.(null)
      }
    }
    document.addEventListener('mousedown', onDocClick)
    return () => document.removeEventListener('mousedown', onDocClick)
  }, [onHighlightChange])

  function emitHighlight(index, list = filtered) {
    if (!open || !list.length) {
      onHighlightChange?.(null)
      return
    }
    onHighlightChange?.(list[index] || list[0] || null)
  }

  function pick(opt) {
    if (!opt) return
    onChange(opt.value)
    setOpen(false)
    onHighlightChange?.(null)
    onSelectOption?.(opt)
  }

  function onKeyDown(e) {
    if (e.key === 'Tab' && open && filtered.length) {
      const opt = filtered[highlight] || filtered[0]
      if (opt) {
        e.preventDefault()
        pick(opt)
      }
      return
    }
    if (e.key === 'Escape') {
      if (canFill) {
        onDismissFill?.()
        e.preventDefault()
        return
      }
      if (open) {
        setOpen(false)
        onHighlightChange?.(null)
        e.preventDefault()
      }
      return
    }
    if (!open && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
      setOpen(true)
      emitHighlight(0)
      e.preventDefault()
      return
    }
    if (!open || !filtered.length) return
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      const next = (highlight + 1) % filtered.length
      setHighlight(next)
      emitHighlight(next)
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      const next = (highlight - 1 + filtered.length) % filtered.length
      setHighlight(next)
      emitHighlight(next)
    } else if (e.key === 'Enter' && open) {
      e.preventDefault()
      pick(filtered[highlight] || filtered[0])
    }
  }

  const helperText = canFill
    ? `Выберите «${fillSuggestion.title}» в списке — заполним структуру${
        fillSuggestion.summary ? ` · ${fillSuggestion.summary}` : ''
      }`
    : hint || (open && filtered.length ? 'Клик или Enter — подставить вариант' : '')

  return (
    <div ref={rootRef} className="relative">
      <div className="relative">
        {ghostSuffix ? (
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 flex items-center overflow-hidden rounded px-3 py-2 text-sm"
          >
            <span className="whitespace-pre text-transparent">{value}</span>
            <span className="whitespace-pre text-ink-muted/45">{ghostSuffix}</span>
          </div>
        ) : null}
        <input
          className="field-input relative bg-transparent"
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          autoComplete="off"
          disabled={disabled}
          value={value}
          placeholder={ghostSuffix ? '' : placeholder}
          onChange={(e) => {
            onChange(e.target.value)
            setOpen(true)
            window.setTimeout(() => emitHighlight(0), 0)
          }}
          onFocus={() => {
            setOpen(true)
            window.setTimeout(() => emitHighlight(highlight || 0), 0)
          }}
          onKeyDown={onKeyDown}
        />
      </div>
      {helperText ? (
        <p className="mt-1 text-xs text-ink-muted">{helperText}</p>
      ) : null}
      {open && filtered.length > 0 ? (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded border border-gray-200 bg-white py-1 shadow-lg"
        >
          {filtered.map((opt, index) => {
            const active = index === highlight
            return (
              <li key={opt.id} role="option" aria-selected={active}>
                <button
                  type="button"
                  className={`flex w-full flex-col items-start px-3 py-2 text-left text-sm ${
                    active ? 'bg-brand/10' : 'hover:bg-gray-50'
                  }`}
                  onMouseEnter={() => {
                    setHighlight(index)
                    emitHighlight(index)
                  }}
                  onClick={() => pick(opt)}
                >
                  <span className="font-semibold text-ink">{opt.label}</span>
                  {opt.hint ? (
                    <span className="mt-0.5 text-xs text-ink-muted line-clamp-2">{opt.hint}</span>
                  ) : null}
                </button>
              </li>
            )
          })}
        </ul>
      ) : null}
    </div>
  )
}
