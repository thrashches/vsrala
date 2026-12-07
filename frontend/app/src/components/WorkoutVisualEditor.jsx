import { useMemo, useRef, useState } from 'react'
import {
  defaultPowerThresholds,
  formatClock,
  formatDurationHuman,
  pctToWatts,
  stepIntensityRange,
  zoneColorForPct,
} from '../lib/intervalsSyntax'

const PRIMARY_MODES = [
  { id: 'power_pct', label: '% FTP' },
  { id: 'power_watts', label: 'Вт' },
  { id: 'power_zone', label: 'Зона мощности' },
  { id: 'hr_pct', label: '% пульса' },
  { id: 'hr_bpm', label: 'уд/мин' },
  { id: 'hr_zone', label: 'Зона пульса' },
  { id: 'freeride', label: 'Freeride' },
]

const SECONDARY_MODES = [
  { id: 'none', label: 'Нет' },
  { id: 'cadence', label: 'Каденс (rpm)' },
  { id: 'hr_bpm', label: 'Пульс (уд/мин)' },
  { id: 'hr_pct', label: '% пульса' },
  { id: 'hr_zone', label: 'Зона пульса' },
  { id: 'power_watts', label: 'Мощность (Вт)' },
]

function expandSteps(doc) {
  const items = []
  for (const section of doc?.sections || []) {
    const repeats = Math.max(1, Number(section.repeats || 1))
    for (let r = 0; r < repeats; r += 1) {
      for (const step of section.steps || []) {
        items.push({
          step,
          sectionName: section.name,
          repeatIndex: r,
          repeats,
        })
      }
    }
  }
  return items
}

function stepLabel(step) {
  const t = step?.target
  const bits = []
  if (!t) {
    bits.push(step?.type === 'ramp' ? 'ramp' : '—')
  } else if (t.type === 'freeride') {
    bits.push('free')
  } else if (t.type === 'percent') {
    const a = t.from
    const b = t.to ?? a
    const suffix = t.kind === 'hr' ? '% HR' : t.kind === 'pace' ? '% pace' : '%'
    bits.push(a === b ? `${a}${suffix}` : `${a}-${b}${suffix}`)
  } else if (t.type === 'zone') {
    const base = t.from === t.to ? `Z${t.from}` : `Z${t.from}-${t.to}`
    bits.push(t.kind === 'hr' ? `${base} HR` : base)
  } else if (t.type === 'watts') {
    bits.push(t.from === t.to ? `${t.from}w` : `${t.from}-${t.to}w`)
  } else if (t.type === 'bpm') {
    bits.push(t.from === t.to ? `${t.from}bpm` : `${t.from}-${t.to}bpm`)
  } else {
    bits.push(t.type)
  }
  if (step?.cadence) {
    const a = step.cadence.from
    const b = step.cadence.to ?? a
    bits.push(a === b ? `${a}rpm` : `${a}-${b}rpm`)
  }
  return bits.join(' · ')
}

function detectPrimaryMode(target) {
  if (!target) return 'power_pct'
  if (target.type === 'freeride') return 'freeride'
  if (target.type === 'watts') return 'power_watts'
  if (target.type === 'bpm') return 'hr_bpm'
  if (target.type === 'zone') return target.kind === 'hr' ? 'hr_zone' : 'power_zone'
  if (target.type === 'percent') {
    if (target.kind === 'hr') return 'hr_pct'
    return 'power_pct'
  }
  return 'power_pct'
}

function detectSecondaryMode(step) {
  if (step?.cadence) return 'cadence'
  const extra = (step?.extra_targets || [])[0]
  if (!extra) return 'none'
  if (extra.type === 'bpm') return 'hr_bpm'
  if (extra.type === 'watts') return 'power_watts'
  if (extra.type === 'zone' && extra.kind === 'hr') return 'hr_zone'
  if (extra.type === 'percent' && extra.kind === 'hr') return 'hr_pct'
  if (extra.type === 'zone') return 'power_zone'
  if (extra.type === 'percent') return 'power_pct'
  return 'none'
}

function numPair(target, fallbackFrom = 90, fallbackTo = null) {
  const from = Number(target?.from ?? fallbackFrom)
  const to = Number(target?.to ?? fallbackTo ?? from)
  return {
    from: Number.isFinite(from) ? from : fallbackFrom,
    to: Number.isFinite(to) ? to : (fallbackTo ?? fallbackFrom),
  }
}

function buildTargetFromMode(mode, from, to, { ftp, maxHr } = {}) {
  const a = Number(from)
  const b = Number(to ?? from)
  switch (mode) {
    case 'freeride':
      return { type: 'freeride' }
    case 'power_watts':
      return { type: 'watts', from: a || (ftp ? Math.round(ftp * 0.9) : 200), to: b || a || (ftp ? Math.round(ftp * 0.9) : 200) }
    case 'power_zone':
      return { type: 'zone', kind: 'power', from: Math.min(7, Math.max(1, a || 3)), to: Math.min(7, Math.max(1, b || a || 3)) }
    case 'hr_pct':
      return { type: 'percent', kind: 'hr', from: a || 80, to: b || a || 80 }
    case 'hr_bpm':
      return { type: 'bpm', from: a || (maxHr ? Math.round(maxHr * 0.8) : 140), to: b || a || (maxHr ? Math.round(maxHr * 0.8) : 140) }
    case 'hr_zone':
      return { type: 'zone', kind: 'hr', from: Math.min(7, Math.max(1, a || 3)), to: Math.min(7, Math.max(1, b || a || 3)) }
    case 'power_pct':
    default:
      return { type: 'percent', kind: 'power', from: a || 90, to: b || a || 90 }
  }
}

function RangeFields({
  labelFrom,
  labelTo,
  from,
  to,
  min,
  max,
  step = 1,
  onChange,
  single = false,
}) {
  return (
    <div className={`grid gap-3 ${single ? 'grid-cols-1' : 'grid-cols-2'}`}>
      <label className="block text-sm">
        <span className="field-label">{labelFrom}</span>
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          className="field-input"
          value={from}
          onChange={(e) => {
            const next = Number(e.target.value)
            onChange(next, single ? next : to)
          }}
        />
      </label>
      {single ? null : (
        <label className="block text-sm">
          <span className="field-label">{labelTo}</span>
          <input
            type="number"
            min={min}
            max={max}
            step={step}
            className="field-input"
            value={to}
            onChange={(e) => onChange(from, Number(e.target.value))}
          />
        </label>
      )}
    </div>
  )
}

function zoneOptionLabel(zones, index) {
  const z = zones?.[index]
  if (!z) return `Z${index + 1}`
  const name = z.name || `Z${index + 1}`
  if (z.min != null || z.max != null) {
    const hi = z.max == null ? '∞' : z.max
    return `Z${index + 1} · ${name} (${z.min ?? 0}–${hi})`
  }
  return `Z${index + 1} · ${name}`
}

function StepTargetEditor({
  step,
  ftp,
  maxHr,
  powerZones,
  hrZones,
  onChange,
}) {
  const primaryMode = detectPrimaryMode(step?.target)
  const secondaryMode = detectSecondaryMode(step)
  const isRamp = step?.type === 'ramp'
  const pair = numPair(
    step?.target,
    primaryMode.startsWith('hr') ? 80 : 90,
    isRamp ? (step?.target?.to ?? 75) : null,
  )
  const cadencePair = numPair(step?.cadence, 85, 95)
  const extra = (step?.extra_targets || [])[0]
  const extraPair = numPair(extra, secondaryMode === 'hr_bpm' ? 140 : 80)

  function patchStep(patch) {
    onChange({ ...step, ...patch })
  }

  function setPrimaryMode(mode) {
    if (mode === 'freeride') {
      patchStep({
        type: 'step',
        target: { type: 'freeride' },
        extra_targets: step.extra_targets || [],
      })
      return
    }
    const nextTarget = buildTargetFromMode(mode, pair.from, isRamp ? pair.to : pair.from, { ftp, maxHr })
    const keepRamp =
      isRamp &&
      (mode === 'power_pct' || mode === 'hr_pct' || mode === 'power_watts' || mode === 'hr_bpm')
    patchStep({
      type: keepRamp ? 'ramp' : isRamp ? 'step' : step.type,
      target: nextTarget,
    })
  }

  function setPrimaryRange(from, to) {
    const next = buildTargetFromMode(primaryMode, from, to, { ftp, maxHr })
    patchStep({ target: next })
  }

  function setSecondaryMode(mode) {
    if (mode === 'none') {
      const next = { ...step }
      delete next.cadence
      next.extra_targets = []
      onChange(next)
      return
    }
    if (mode === 'cadence') {
      const next = { ...step, cadence: { from: cadencePair.from, to: cadencePair.to } }
      // keep non-cadence extras cleared when switching to cadence-only secondary
      next.extra_targets = []
      onChange(next)
      return
    }
    const nextExtra = buildTargetFromMode(mode, extraPair.from, extraPair.to, { ftp, maxHr })
    const next = { ...step, extra_targets: [nextExtra] }
    delete next.cadence
    onChange(next)
  }

  function setCadenceRange(from, to) {
    patchStep({ cadence: { from, to } })
  }

  function setExtraRange(from, to) {
    const mode = secondaryMode === 'none' || secondaryMode === 'cadence' ? 'hr_bpm' : secondaryMode
    patchStep({
      extra_targets: [buildTargetFromMode(mode, from, to, { ftp, maxHr })],
    })
  }

  const showPrimaryRange = primaryMode !== 'freeride'
  const primaryIsZone = primaryMode === 'power_zone' || primaryMode === 'hr_zone'
  const zones = primaryMode === 'hr_zone' ? hrZones : powerZones

  return (
    <div className="space-y-3 rounded border border-gray-200 bg-white p-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block text-sm">
          <span className="field-label">Длительность, мин</span>
          <input
            type="number"
            min={0.5}
            step={0.5}
            className="field-input"
            value={
              step?.duration?.type === 'time'
                ? Math.round((Number(step.duration.seconds || 0) / 60) * 10) / 10
                : ''
            }
            onChange={(e) => {
              const mins = Number(e.target.value)
              if (!Number.isFinite(mins) || mins <= 0) return
              patchStep({ duration: { type: 'time', seconds: Math.round(mins * 60) } })
            }}
          />
        </label>
        <label className="block text-sm sm:col-span-1 lg:col-span-2">
          <span className="field-label">Основная цель</span>
          <select
            className="field-input"
            value={primaryMode}
            onChange={(e) => setPrimaryMode(e.target.value)}
          >
            {PRIMARY_MODES.map((m) => (
              <option key={m.id} value={m.id}>{m.label}</option>
            ))}
          </select>
        </label>
        <label className="block text-sm">
          <span className="field-label">Тип шага</span>
          <select
            className="field-input"
            value={isRamp ? 'ramp' : 'step'}
            onChange={(e) => {
              const nextType = e.target.value
              if (nextType === 'ramp') {
                const t = step.target?.type === 'percent'
                  ? step.target
                  : { type: 'percent', kind: 'power', from: 50, to: 75 }
                patchStep({
                  type: 'ramp',
                  target: {
                    type: 'percent',
                    kind: t.kind === 'hr' ? 'hr' : 'power',
                    from: t.from ?? 50,
                    to: t.to ?? 75,
                  },
                })
              } else {
                patchStep({ type: 'step' })
              }
            }}
          >
            <option value="step">Постоянный</option>
            <option value="ramp">Ramp</option>
          </select>
        </label>
      </div>

      {showPrimaryRange ? (
        primaryIsZone ? (
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block text-sm">
              <span className="field-label">{isRamp ? 'Зона от' : 'Зона'}</span>
              <select
                className="field-input"
                value={pair.from}
                onChange={(e) => setPrimaryRange(Number(e.target.value), isRamp ? pair.to : Number(e.target.value))}
              >
                {Array.from({ length: 7 }, (_, i) => (
                  <option key={i + 1} value={i + 1}>{zoneOptionLabel(zones, i)}</option>
                ))}
              </select>
            </label>
            {isRamp ? (
              <label className="block text-sm">
                <span className="field-label">Зона до</span>
                <select
                  className="field-input"
                  value={pair.to}
                  onChange={(e) => setPrimaryRange(pair.from, Number(e.target.value))}
                >
                  {Array.from({ length: 7 }, (_, i) => (
                    <option key={i + 1} value={i + 1}>{zoneOptionLabel(zones, i)}</option>
                  ))}
                </select>
              </label>
            ) : null}
          </div>
        ) : (
          <RangeFields
            labelFrom={isRamp || pair.from !== pair.to ? 'От' : 'Значение'}
            labelTo="До"
            from={pair.from}
            to={pair.to}
            min={primaryMode.includes('watts') ? 20 : primaryMode.includes('bpm') ? 60 : 20}
            max={primaryMode.includes('watts') ? 2000 : primaryMode.includes('bpm') ? 230 : 220}
            single={!isRamp && pair.from === pair.to}
            onChange={(from, to) => setPrimaryRange(from, to)}
          />
        )
      ) : (
        <p className="text-xs text-ink-muted">Freeride — без целевой мощности (ERG off).</p>
      )}

      {!isRamp && showPrimaryRange && pair.from === pair.to ? (
        <button
          type="button"
          className="text-xs text-brand hover:underline"
          onClick={() => setPrimaryRange(pair.from, Math.round(Number(pair.from) * 1.05) || pair.from + 5)}
        >
          Задать диапазон (от–до)
        </button>
      ) : null}
      {!isRamp && showPrimaryRange && pair.from !== pair.to ? (
        <button
          type="button"
          className="text-xs text-brand hover:underline"
          onClick={() => setPrimaryRange(pair.from, pair.from)}
        >
          Сделать одно значение
        </button>
      ) : null}

      <div className="border-t border-gray-100 pt-3">
        <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-ink-muted">
          Доп. цель
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm">
            <span className="field-label">Тип</span>
            <select
              className="field-input"
              value={secondaryMode}
              onChange={(e) => setSecondaryMode(e.target.value)}
            >
              {SECONDARY_MODES.map((m) => (
                <option key={m.id} value={m.id}>{m.label}</option>
              ))}
            </select>
          </label>
          {secondaryMode === 'cadence' ? (
            <RangeFields
              labelFrom="Каденс от"
              labelTo="До"
              from={cadencePair.from}
              to={cadencePair.to}
              min={40}
              max={140}
              onChange={setCadenceRange}
            />
          ) : null}
          {secondaryMode !== 'none' && secondaryMode !== 'cadence' ? (
            secondaryMode === 'hr_zone' || secondaryMode === 'power_zone' ? (
              <label className="block text-sm">
                <span className="field-label">Зона</span>
                <select
                  className="field-input"
                  value={extraPair.from}
                  onChange={(e) => setExtraRange(Number(e.target.value), Number(e.target.value))}
                >
                  {Array.from({ length: 7 }, (_, i) => (
                    <option key={i + 1} value={i + 1}>
                      {zoneOptionLabel(secondaryMode === 'hr_zone' ? hrZones : powerZones, i)}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <RangeFields
                labelFrom="От"
                labelTo="До"
                from={extraPair.from}
                to={extraPair.to}
                min={20}
                max={secondaryMode === 'power_watts' ? 2000 : 230}
                onChange={setExtraRange}
              />
            )
          ) : (
            secondaryMode === 'none' ? (
              <p className="self-end pb-2 text-xs text-ink-muted">
                Можно добавить каденс или вторую цель (пульс/мощность), как в Garmin и Zwift.
              </p>
            ) : null
          )}
        </div>
      </div>
    </div>
  )
}

function stepSeconds(step) {
  return step?.duration?.type === 'time' ? Number(step.duration.seconds || 0) : 0
}

function niceTimeStep(totalSec) {
  if (totalSec <= 600) return 60
  if (totalSec <= 1800) return 300
  if (totalSec <= 3600) return 600
  if (totalSec <= 7200) return 900
  return 1800
}

function yTicksPct(maxPct) {
  const step = maxPct > 140 ? 25 : 20
  const ticks = []
  for (let v = 0; v <= maxPct + 0.01; v += step) ticks.push(v)
  if (!ticks.includes(100) && 100 <= maxPct) ticks.push(100)
  return ticks.sort((a, b) => a - b)
}

function yTicksWatts(maxWatts) {
  const step = maxWatts > 450 ? 50 : maxWatts > 300 ? 40 : 30
  const ticks = []
  for (let v = 0; v <= maxWatts + 0.01; v += step) ticks.push(Math.round(v))
  return [...new Set(ticks)].sort((a, b) => a - b)
}

function BlockShape({
  fromPct,
  toPct,
  maxPct,
  color,
  isRamp,
  opacity = 1,
}) {
  const lo = Math.min(fromPct, toPct)
  const hi = Math.max(fromPct, toPct)
  const loH = (lo / maxPct) * 100
  const hiH = (hi / maxPct) * 100
  const hasRange = Math.abs(fromPct - toPct) > 0.5
  // Intervals-style: solid body to the lower bound, softer band for the range delta
  const rangeOpacity = Math.min(opacity * 0.45, 0.5)

  if (isRamp) {
    const leftTop = 100 - (fromPct / maxPct) * 100
    const rightTop = 100 - (toPct / maxPct) * 100
    return (
      <div
        className="absolute inset-0 w-full"
        style={{
          background: `linear-gradient(90deg, ${zoneColorForPct(fromPct)}, ${zoneColorForPct(toPct)})`,
          clipPath: `polygon(0 ${leftTop}%, 100% ${rightTop}%, 100% 100%, 0 100%)`,
          opacity,
        }}
      />
    )
  }

  if (hasRange) {
    return (
      <>
        <div
          className="absolute inset-x-0 bottom-0 w-full rounded-b-sm"
          style={{
            height: `${Math.max(loH, 1)}%`,
            background: color,
            opacity,
          }}
        />
        <div
          className="absolute inset-x-0 w-full rounded-t-sm"
          style={{
            bottom: `${loH}%`,
            height: `${Math.max(hiH - loH, 1.5)}%`,
            background: color,
            opacity: rangeOpacity,
            boxShadow: 'inset 0 0 0 1px rgba(255,255,255,0.2)',
          }}
        />
      </>
    )
  }

  return (
    <div
      className="absolute inset-x-0 bottom-0 w-full rounded-sm"
      style={{
        height: `${Math.max(hiH, 1.5)}%`,
        background: color,
        opacity,
      }}
    />
  )
}

function WorkoutChart({
  doc,
  previewDoc = null,
  ftp = null,
  selectedIndex = null,
  onSelectIndex,
}) {
  const plotRef = useRef(null)
  const [hover, setHover] = useState(null)
  const items = useMemo(() => expandSteps(doc), [doc])
  const previewItems = useMemo(
    () => (previewDoc ? expandSteps(previewDoc) : []),
    [previewDoc],
  )

  const totalSec = items.reduce((sum, it) => sum + stepSeconds(it.step), 0)
  const previewTotal = previewItems.reduce((sum, it) => sum + stepSeconds(it.step), 0)
  const axisTotal = Math.max(totalSec, previewTotal, 1)

  const maxPct = useMemo(() => {
    let max = 120
    for (const it of [...items, ...previewItems]) {
      const range = stepIntensityRange(it.step, ftp)
      max = Math.max(max, range.from, range.to)
    }
    return Math.min(180, Math.ceil(max / 10) * 10 + 10)
  }, [items, previewItems, ftp])

  const thresholds = useMemo(
    () => defaultPowerThresholds(ftp).filter((t) => t.pct <= maxPct),
    [ftp, maxPct],
  )
  const useWatts = Boolean(ftp && ftp > 0)
  const maxWatts = useWatts ? Math.round((maxPct / 100) * ftp) : null
  const axisTicks = useWatts ? yTicksWatts(maxWatts) : yTicksPct(maxPct)
  const timeStep = niceTimeStep(axisTotal)
  const timeMarks = []
  for (let t = 0; t <= axisTotal; t += timeStep) timeMarks.push(t)
  if (timeMarks[timeMarks.length - 1] !== axisTotal) timeMarks.push(axisTotal)

  function updateHover(item, index, secs, range, e) {
    const plot = plotRef.current
    if (!plot) return
    const rect = plot.getBoundingClientRect()
    setHover({
      index,
      label: stepLabel(item.step),
      section: item.sectionName,
      secs,
      range,
      wattsFrom: pctToWatts(range.from, ftp),
      wattsTo: pctToWatts(range.to, ftp),
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    })
  }

  function renderLane(laneItems, { ghost = false, interactive = true } = {}) {
    const laneTotal = laneItems.reduce((sum, it) => sum + Math.max(stepSeconds(it.step), 1), 0) || 1
    let cursor = 0
    return laneItems.map((item, index) => {
      const secs = Math.max(stepSeconds(item.step), 1)
      const leftPct = (cursor / laneTotal) * 100
      const widthPct = (secs / laneTotal) * 100
      cursor += secs
      const range = stepIntensityRange(item.step, ftp)
      const mid = (range.from + range.to) / 2
      const color = zoneColorForPct(mid)
      const isSelected = !ghost && selectedIndex === index
      const isRamp = item.step?.type === 'ramp'

      return (
        <div
          key={`${ghost ? 'g' : 'm'}-${item.sectionName}-${index}`}
          className={`absolute top-0 bottom-0 ${interactive ? 'cursor-pointer' : 'pointer-events-none'} ${
            isSelected ? 'z-10 ring-2 ring-brand ring-inset' : ''
          }`}
          style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
          onClick={interactive ? () => onSelectIndex?.(index) : undefined}
          onMouseEnter={interactive ? (e) => updateHover(item, index, secs, range, e) : undefined}
          onMouseMove={interactive ? (e) => updateHover(item, index, secs, range, e) : undefined}
          onMouseLeave={interactive ? () => setHover((prev) => (prev?.index === index ? null : prev)) : undefined}
        >
          <BlockShape
            fromPct={range.from}
            toPct={range.to}
            maxPct={maxPct}
            color={color}
            isRamp={isRamp}
            opacity={ghost ? 0.3 : 0.92}
          />
        </div>
      )
    })
  }

  const empty = items.length === 0 && previewItems.length === 0

  const ftpThreshold = thresholds.find((t) => t.pct === 100) || null
  const axisMax = useWatts ? maxWatts : maxPct

  return (
    <div className="overflow-x-auto rounded border border-gray-200 bg-white py-3 pl-1.5 pr-3">
      <div className="relative min-w-[560px]">
        <div className="grid grid-cols-[1.75rem_1fr] gap-x-1">
          <div className="flex h-5 items-end justify-end pb-1 text-[9px] leading-none text-ink-muted">
            {useWatts ? 'Вт' : '%'}
          </div>
          <div className="flex h-5 items-end justify-end pb-1 text-[10px] text-ink-muted">
            {previewDoc ? <span className="text-brand">Превью варианта</span> : null}
          </div>

          <div className="relative h-52">
            {axisTicks.map((value) => {
              const ratio = axisMax > 0 ? value / axisMax : 0
              const bottom = ratio * 100
              const atBottom = value <= 0
              const atTop = value >= axisMax
              return (
                <div
                  key={`y-${value}`}
                  className={`absolute right-0 text-[10px] tabular-nums leading-none text-ink-muted ${
                    atBottom || atTop ? '' : '-translate-y-1/2'
                  }`}
                  style={{
                    bottom: atBottom ? 0 : atTop ? undefined : `${bottom}%`,
                    top: atTop ? 0 : undefined,
                  }}
                >
                  {value}
                </div>
              )
            })}
          </div>

          <div ref={plotRef} className="relative h-52 border-l border-b border-gray-300 bg-gray-50/80">
            {thresholds.map((t) => {
              const bottom = (t.pct / maxPct) * 100
              const isFtp = t.pct === 100
              return (
                <div
                  key={`th-line-${t.pct}`}
                  className="pointer-events-none absolute inset-x-0 z-[1]"
                  style={{ bottom: `${bottom}%` }}
                >
                  <div
                    className={`border-t ${isFtp ? 'border-amber-500/80' : 'border-gray-300'}`}
                    style={{ borderTopStyle: 'dashed' }}
                  />
                </div>
              )
            })}
            {ftpThreshold ? (
              <div
                className="pointer-events-none absolute right-1 z-[4]"
                style={{ bottom: `${(ftpThreshold.pct / maxPct) * 100}%` }}
              >
                <span className="-translate-y-full inline-block rounded bg-white/90 px-1 text-[9px] font-semibold leading-4 text-amber-700">
                  {ftpThreshold.label}
                  {ftpThreshold.watts != null
                    ? ` ${ftpThreshold.watts}Вт`
                    : ` ${ftpThreshold.pct}%`}
                </span>
              </div>
            ) : null}

            {empty ? (
              <div className="flex h-full items-center justify-center text-sm text-ink-muted">
                Добавьте шаги или выберите шаблон в названии
              </div>
            ) : (
              <>
                {previewItems.length ? (
                  <div className="absolute inset-0 z-[2]">
                    {renderLane(previewItems, { ghost: true, interactive: false })}
                  </div>
                ) : null}
                {items.length ? (
                  <div className="absolute inset-0 z-[3]">
                    {renderLane(items, { ghost: false, interactive: true })}
                  </div>
                ) : null}
              </>
            )}

            {hover ? (
              <div
                className="pointer-events-none absolute z-20 max-w-[220px] rounded border border-gray-200 bg-white px-2 py-1.5 text-[11px] text-ink shadow-lg"
                style={{
                  left: Math.min(Math.max(8, hover.x + 12), Math.max(8, (plotRef.current?.clientWidth || 240) - 180)),
                  top: Math.min(Math.max(8, hover.y - 48), 140),
                }}
              >
                <div className="font-semibold">{hover.section}</div>
                <div>{hover.label}</div>
                <div className="text-ink-muted">
                  {formatDurationHuman(hover.secs)}
                  {hover.wattsFrom != null
                    ? Math.abs(hover.wattsFrom - (hover.wattsTo || hover.wattsFrom)) > 0
                      ? ` · ${hover.wattsFrom}–${hover.wattsTo}Вт`
                      : ` · ${hover.wattsFrom}Вт`
                    : Math.abs(hover.range.from - hover.range.to) > 0.5
                      ? ` · ${Math.round(hover.range.from)}–${Math.round(hover.range.to)}%`
                      : ` · ${Math.round(hover.range.from)}%`}
                </div>
              </div>
            ) : null}
          </div>

          <div />
          <div className="relative h-5">
            {timeMarks.map((t) => {
              const left = (t / axisTotal) * 100
              return (
                <div
                  key={`t-${t}`}
                  className={`absolute top-0 text-[10px] text-ink-muted ${
                    t <= 0 ? 'translate-x-0' : t >= axisTotal ? '-translate-x-full' : '-translate-x-1/2'
                  }`}
                  style={{ left: `${left}%` }}
                >
                  <div className={`h-1.5 w-px bg-gray-400 ${t <= 0 ? '' : t >= axisTotal ? 'ml-auto' : 'mx-auto'}`} />
                  <div>{formatClock(t)}</div>
                </div>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}

/**
 * ZWO-like visual bars for a workout_doc.
 */
export default function WorkoutVisualEditor({
  doc,
  previewDoc = null,
  ftp = null,
  maxHr = null,
  powerZones = [],
  hrZones = [],
  selectedIndex = null,
  onSelectIndex,
  onChangeSelected,
}) {
  const items = expandSteps(doc)
  const selected = selectedIndex != null ? items[selectedIndex] : null

  return (
    <div className="space-y-3">
      <WorkoutChart
        doc={doc}
        previewDoc={previewDoc}
        ftp={ftp}
        selectedIndex={selectedIndex}
        onSelectIndex={onSelectIndex}
      />

      {selected && onChangeSelected ? (
        <div className="space-y-2">
          <div className="text-xs text-ink-muted">
            {selected.sectionName}
            {selected.repeats > 1 ? ` · повтор ${selected.repeatIndex + 1}/${selected.repeats}` : ''}
            {' · '}
            {stepLabel(selected.step)}
          </div>
          <StepTargetEditor
            step={selected.step}
            ftp={ftp}
            maxHr={maxHr}
            powerZones={powerZones}
            hrZones={hrZones}
            onChange={(nextStep) => onChangeSelected(selectedIndex, nextStep)}
          />
        </div>
      ) : (
        <p className="text-xs text-ink-muted">Выберите блок на шкале, чтобы задать цели шага.</p>
      )}
    </div>
  )
}

export function applyExpandedStepChange(doc, expandedIndex, nextStep) {
  const next = structuredClone(doc || { version: 1, sections: [] })
  let cursor = 0
  for (const section of next.sections || []) {
    const repeats = Math.max(1, Number(section.repeats || 1))
    const stepCount = (section.steps || []).length
    for (let r = 0; r < repeats; r += 1) {
      for (let s = 0; s < stepCount; s += 1) {
        if (cursor === expandedIndex) {
          section.steps[s] = nextStep
          return next
        }
        cursor += 1
      }
    }
  }
  return next
}

function powerTarget(fromPct, toPct, ftp) {
  if (ftp && ftp > 0) {
    const from = Math.round((ftp * fromPct) / 100)
    const to = Math.round((ftp * toPct) / 100)
    return { type: 'watts', from, to }
  }
  return { type: 'percent', kind: 'power', from: fromPct, to: toPct }
}

export function appendPreset(doc, preset, { ftp = null } = {}) {
  const next = structuredClone(doc || { version: 1, sections: [] })
  if (!next.sections) next.sections = []

  if (preset === 'warmup') {
    next.sections.unshift({
      type: 'section',
      name: 'Warmup',
      repeats: 1,
      steps: [
        {
          type: 'ramp',
          cue: null,
          duration: { type: 'time', seconds: 600 },
          target: powerTarget(50, 75, ftp),
        },
      ],
    })
  } else if (preset === 'steady') {
    next.sections.push({
      type: 'section',
      name: 'Steady',
      repeats: 1,
      steps: [
        {
          type: 'step',
          cue: null,
          duration: { type: 'time', seconds: 1200 },
          target: powerTarget(70, 70, ftp),
          cadence: { from: 85, to: 95 },
        },
      ],
    })
  } else if (preset === 'intervals') {
    next.sections.push({
      type: 'section',
      name: 'Main Set',
      repeats: 4,
      steps: [
        {
          type: 'step',
          cue: null,
          duration: { type: 'time', seconds: 180 },
          target: powerTarget(100, 100, ftp),
          cadence: { from: 90, to: 100 },
        },
        {
          type: 'step',
          cue: null,
          duration: { type: 'time', seconds: 180 },
          target: powerTarget(50, 50, ftp),
        },
      ],
    })
  } else if (preset === 'cooldown') {
    next.sections.push({
      type: 'section',
      name: 'Cooldown',
      repeats: 1,
      steps: [
        {
          type: 'ramp',
          cue: null,
          duration: { type: 'time', seconds: 600 },
          target: powerTarget(60, 40, ftp),
        },
      ],
    })
  } else if (preset === 'freeride') {
    next.sections.push({
      type: 'section',
      name: 'Freeride',
      repeats: 1,
      steps: [
        {
          type: 'step',
          cue: null,
          duration: { type: 'time', seconds: 600 },
          target: { type: 'freeride' },
        },
      ],
    })
  }
  return next
}
