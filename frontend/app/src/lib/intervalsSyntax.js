/** Intervals.icu workout text parser / serializer (JS mirror of backend). */

const POWER_ZONE_UPPER = [55, 75, 90, 105, 120, 150]
const ZONE_MID = [
  POWER_ZONE_UPPER[0] / 2,
  (POWER_ZONE_UPPER[0] + POWER_ZONE_UPPER[1]) / 2,
  (POWER_ZONE_UPPER[1] + POWER_ZONE_UPPER[2]) / 2,
  (POWER_ZONE_UPPER[2] + POWER_ZONE_UPPER[3]) / 2,
  (POWER_ZONE_UPPER[3] + POWER_ZONE_UPPER[4]) / 2,
  (POWER_ZONE_UPPER[4] + POWER_ZONE_UPPER[5]) / 2,
  165,
]

const ZONE_COLORS = [
  '#9CA3AF',
  '#3B82F6',
  '#22C55E',
  '#EAB308',
  '#F97316',
  '#EF4444',
  '#A855F7',
]

export class WorkoutSyntaxError extends Error {
  constructor(message) {
    super(message)
    this.name = 'WorkoutSyntaxError'
  }
}

function parseDurationToken(token) {
  const t = token.trim()
  let m = t.match(/^(?:(\d+)\s*h)?(?:(\d+)\s*m)?(?:(\d+)\s*s)?$/i)
  if (m && (m[1] || m[2] || m[3])) {
    return (Number(m[1] || 0) * 3600) + (Number(m[2] || 0) * 60) + Number(m[3] || 0)
  }
  m = t.match(/^(?:(\d+):)?(\d{1,2}):(\d{2})$/)
  if (m) {
    if (m[1] != null) return Number(m[1]) * 3600 + Number(m[2]) * 60 + Number(m[3])
    return Number(m[2]) * 60 + Number(m[3])
  }
  m = t.match(/^(\d+)\s*'(?:(\d+)\s*")?$/)
  if (m) return Number(m[1]) * 60 + Number(m[2] || 0)
  m = t.match(/^(\d+)\s*"$/)
  if (m) return Number(m[1])
  return null
}

function parseDistanceToken(token) {
  const m = token.trim().match(/^(\d+(?:\.\d+)?)\s*(mtr|km|mi|yrd|yd)$/i)
  if (!m) return null
  let unit = m[2].toLowerCase()
  if (unit === 'yd') unit = 'yrd'
  return { value: Number(m[1]), unit }
}

function formatDuration(seconds) {
  const s = Math.max(0, Math.round(seconds || 0))
  if (!s) return '0s'
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const parts = []
  if (h) parts.push(`${h}h`)
  if (m) parts.push(`${m}m`)
  if (sec && !h) parts.push(`${sec}s`)
  else if (sec && h && !m) parts.push(`${sec}s`)
  return parts.join('') || '0s'
}

export function formatDurationHuman(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  if (h && m) return `${h}ч ${m}м`
  if (h) return `${h}ч`
  if (m) return `${m}м`
  return `${s}с`
}

function parseTargetToken(token) {
  const t = token.trim()
  if (!t) return null
  if (/^freeride$/i.test(t)) return { type: 'freeride' }
  if (/^ramp$/i.test(t)) return { type: 'ramp_marker' }

  let m = t.match(/^Z(\d)(?:\s*-\s*Z?(\d))?(?:\s+(HR|pace))?$/i)
  if (m) {
    return {
      type: 'zone',
      kind: (m[3] || 'power').toLowerCase(),
      from: Number(m[1]),
      to: Number(m[2] || m[1]),
    }
  }

  m = t.match(/^(\d+(?:\.\d+)?)(?:%?\s*-\s*(\d+(?:\.\d+)?))?%(?:\s+(power|HR|pace|LTHR))?$/i)
  if (m) {
    let kind = (m[3] || 'power').toLowerCase()
    if (kind === 'lthr') kind = 'hr'
    return { type: 'percent', kind, from: Number(m[1]), to: Number(m[2] || m[1]) }
  }

  m = t.match(/^(\d+)(?:\s*-\s*(\d+))?\s*w(?:atts?)?$/i)
  if (m) return { type: 'watts', from: Number(m[1]), to: Number(m[2] || m[1]) }

  m = t.match(/^(\d+)(?:\s*-\s*(\d+))?\s*bpm$/i)
  if (m) return { type: 'bpm', from: Number(m[1]), to: Number(m[2] || m[1]) }

  m = t.match(/^(\d+:\d{2})(?:\s*-\s*(\d+:\d{2}))?(?:\/(km|mi|100m|100y|500m|400m|250m))?\s+pace$/i)
  if (m) {
    return {
      type: 'pace_abs',
      from: m[1],
      to: m[2] || m[1],
      unit: (m[3] || 'km').toLowerCase(),
    }
  }
  return null
}

function parseCadenceToken(token) {
  const m = token.trim().match(/^(\d+)(?:\s*-\s*(\d+))?\s*rpm$/i)
  if (!m) return null
  return { from: Number(m[1]), to: Number(m[2] || m[1]) }
}

function splitStepLine(line) {
  let body = line.trim().slice(1).trim()
  if (body.includes('<!>')) body = body.split('<!>').slice(1).join('<!>').trim()
  const rawTokens = body.split(/\s+/).filter(Boolean)
  const cueParts = []
  let i = 0
  while (i < rawTokens.length) {
    const tok = rawTokens[i]
    if (
      parseDurationToken(tok) != null
      || parseDistanceToken(tok)
      || ['lap', 'press'].includes(tok.toLowerCase())
      || /^freeride$/i.test(tok)
    ) break
    cueParts.push(tok)
    i += 1
  }
  return [cueParts.join(' ').trim(), rawTokens.slice(i)]
}

function parseStepTokens(tokens, cue = '') {
  if (!tokens.length) throw new WorkoutSyntaxError('Пустой шаг тренировки')
  const step = { type: 'step', cue: cue || null }
  let idx = 0

  if (tokens[0].toLowerCase() === 'lap') {
    step.duration = { type: 'lap' }
    idx = tokens[1]?.toLowerCase() === 'press' ? 2 : 1
  } else {
    const dist = parseDistanceToken(tokens[0])
    if (dist) {
      step.duration = { type: 'distance', ...dist }
      idx = 1
    } else {
      const secs = parseDurationToken(tokens[0])
      if (secs == null) throw new WorkoutSyntaxError(`Не удалось разобрать длительность: ${tokens[0]}`)
      step.duration = { type: 'time', seconds: secs }
      idx = 1
    }
  }

  let isRamp = false
  const targets = []
  let cadence = null
  for (const tok of tokens.slice(idx)) {
    if (/^ramp$/i.test(tok)) {
      isRamp = true
      continue
    }
    if (/^freeride$/i.test(tok)) {
      targets.push({ type: 'freeride' })
      continue
    }
    const cad = parseCadenceToken(tok)
    if (cad) {
      cadence = cad
      continue
    }
    const target = parseTargetToken(tok)
    if (target) {
      if (target.type === 'ramp_marker') isRamp = true
      else targets.push(target)
      continue
    }
    // "80% HR" and "Z2 pace" are split into two tokens.
    if (/^(hr|lthr|pace|power)$/i.test(tok) && targets.length) {
      const last = targets[targets.length - 1]
      if (last.type === 'percent' || last.type === 'zone') {
        const kind = tok.toLowerCase()
        last.kind = kind === 'lthr' ? 'hr' : kind
      }
    }
  }

  if (isRamp) step.type = 'ramp'
  if (targets.length) {
    if (
      step.type === 'ramp'
      && targets.length >= 2
      && targets[0].type === 'percent'
      && targets[1].type === 'percent'
    ) {
      step.target = {
        type: 'percent',
        kind: targets[0].kind || 'power',
        from: targets[0].from,
        to: targets[1].to ?? targets[1].from,
      }
    } else {
      step.target = targets[0]
      if (targets.length > 1) step.extra_targets = targets.slice(1)
    }
  }
  if (cadence) step.cadence = cadence
  return step
}

export function parseWorkoutText(text) {
  const lines = String(text || '').replace(/\r\n/g, '\n').replace(/\r/g, '\n').split('\n')
  const sections = []
  let current = null
  let pendingRepeat = null

  const ensureSection = (name = 'Main', repeats = 1) => {
    if (!current) {
      current = { type: 'section', name, repeats, steps: [] }
      sections.push(current)
    }
    return current
  }

  const startSection = (name, repeats = 1) => {
    current = { type: 'section', name: name || 'Main', repeats, steps: [] }
    sections.push(current)
    pendingRepeat = null
  }

  for (const raw of lines) {
    const line = raw.trim()
    if (!line) {
      // Intervals.icu: blank line ends a repeat block
      if (current && Number(current.repeats || 1) > 1) current = null
      pendingRepeat = null
      continue
    }

    if (line.startsWith('-')) {
      const [cue, tokens] = splitStepLine(line)
      if (pendingRepeat && (!current || current.steps.length)) {
        startSection('Intervals', pendingRepeat)
      } else if (pendingRepeat && current && !current.steps.length) {
        current.repeats = pendingRepeat
        pendingRepeat = null
      }
      ensureSection().steps.push(parseStepTokens(tokens, cue))
      continue
    }

    let m = line.match(/^(\d+)\s*[xх]\s*$/i)
    if (m) {
      if (current && Number(current.repeats || 1) > 1) current = null
      pendingRepeat = Number(m[1])
      continue
    }

    m = line.match(/^(.*?)\s+(\d+)\s*[xх]\s*$/i)
    if (m) {
      startSection((m[1] || '').trim() || 'Intervals', Number(m[2]))
      continue
    }

    startSection(line, 1)
  }

  return { version: 1, sections }
}

function fmtNum(value) {
  if (value == null) return '0'
  if (typeof value === 'number' && value === Math.floor(value)) return String(Math.floor(value))
  return String(value)
}

function serializeTarget(target) {
  const t = target?.type
  if (t === 'freeride') return 'freeride'
  if (t === 'zone') {
    const zFrom = target.from || 1
    const zTo = target.to || zFrom
    const kind = target.kind || 'power'
    const base = zFrom === zTo ? `Z${zFrom}` : `Z${zFrom}-Z${zTo}`
    if (kind === 'hr') return `${base} HR`
    if (kind === 'pace') return `${base} pace`
    return base
  }
  if (t === 'percent') {
    const a = target.from
    const b = target.to ?? a
    const kind = target.kind || 'power'
    const pct = a === b ? `${fmtNum(a)}%` : `${fmtNum(a)}-${fmtNum(b)}%`
    if (kind === 'hr') return `${pct} HR`
    if (kind === 'pace') return `${pct} pace`
    return pct
  }
  if (t === 'watts') {
    const a = target.from
    const b = target.to ?? a
    return a === b ? `${a}w` : `${a}-${b}w`
  }
  if (t === 'bpm') {
    const a = target.from
    const b = target.to ?? a
    return a === b ? `${a}bpm` : `${a}-${b}bpm`
  }
  if (t === 'pace_abs') {
    const a = target.from
    const b = target.to ?? a
    const unit = target.unit || 'km'
    const pace = a === b ? a : `${a}-${b}`
    return `${pace}/${unit} pace`
  }
  return ''
}

function serializeStep(step) {
  const parts = []
  if (step.cue) parts.push(String(step.cue))
  const duration = step.duration || {}
  if (duration.type === 'lap') {
    parts.push('lap', 'press')
  } else if (duration.type === 'distance') {
    parts.push(`${fmtNum(duration.value)}${duration.unit || 'mtr'}`)
  } else {
    parts.push(formatDuration(duration.seconds || 0))
  }
  if (step.type === 'ramp') parts.push('ramp')
  const target = step.target
  if (target) {
    if (step.type === 'ramp' && target.type === 'percent') {
      const a = target.from
      const b = target.to ?? a
      const kind = target.kind || 'power'
      let token = `${fmtNum(a)}%-${fmtNum(b)}%`
      if (kind === 'hr') token += ' HR'
      else if (kind === 'pace') token += ' pace'
      parts.push(token)
    } else if (step.type === 'ramp' && target.type === 'watts') {
      const a = target.from
      const b = target.to ?? a
      parts.push(`${fmtNum(a)}-${fmtNum(b)}w`)
    } else {
      const ser = serializeTarget(target)
      if (ser) parts.push(ser)
    }
  }
  for (const extra of step.extra_targets || []) {
    const ser = serializeTarget(extra)
    if (ser) parts.push(ser)
  }
  if (step.cadence) {
    const a = step.cadence.from
    const b = step.cadence.to ?? a
    parts.push(a === b ? `${a}rpm` : `${a}-${b}rpm`)
  }
  return `- ${parts.join(' ')}`
}

export function serializeWorkoutDoc(doc) {
  const lines = []
  if (doc?.title) {
    lines.push(String(doc.title), '')
  }
  for (const section of doc?.sections || []) {
    const name = section.name || 'Main'
    const repeats = Number(section.repeats || 1)
    lines.push(repeats > 1 ? `${name} ${repeats}x` : name)
    for (const step of section.steps || []) lines.push(serializeStep(step))
    lines.push('')
  }
  while (lines.length && lines[lines.length - 1] === '') lines.pop()
  return lines.join('\n')
}

function intensityFactor(step, ftp) {
  const target = step.target
  if (!target) return null
  if (target.type === 'freeride') return 0.55
  if (target.type === 'percent') {
    if ((target.kind || 'power') !== 'power') return null
    const a = Number(target.from || 0)
    const b = Number(target.to ?? a)
    return ((a + b) / 2) / 100
  }
  if (target.type === 'zone') {
    if ((target.kind || 'power') !== 'power') return null
    const zFrom = Math.max(1, Math.min(7, Number(target.from || 1)))
    const zTo = Math.max(1, Math.min(7, Number(target.to || zFrom)))
    const mids = []
    for (let z = zFrom; z <= zTo; z += 1) mids.push(ZONE_MID[z - 1])
    return (mids.reduce((s, v) => s + v, 0) / mids.length) / 100
  }
  if (target.type === 'watts') {
    if (!ftp || ftp <= 0) return null
    const a = Number(target.from || 0)
    const b = Number(target.to ?? a)
    return ((a + b) / 2) / Number(ftp)
  }
  return null
}

function stepDurationSeconds(step) {
  const duration = step.duration || {}
  if (duration.type === 'time') return Number(duration.seconds || 0)
  return 0
}

export function estimateMetrics(doc, ftp = null) {
  let totalSeconds = 0
  let loadSum = 0
  let hasPowerLoad = false

  for (const section of doc?.sections || []) {
    const repeats = Math.max(1, Number(section.repeats || 1))
    let sectionSeconds = 0
    let sectionLoad = 0
    for (const step of section.steps || []) {
      const secs = stepDurationSeconds(step)
      sectionSeconds += secs
      const intensity = intensityFactor(step, ftp)
      if (intensity != null && secs > 0) {
        hasPowerLoad = true
        sectionLoad += (secs * (intensity ** 2)) / 36
      }
    }
    totalSeconds += sectionSeconds * repeats
    loadSum += sectionLoad * repeats
  }

  return {
    duration_seconds: totalSeconds,
    planned_load: hasPowerLoad ? Math.round(loadSum * 10) / 10 : null,
  }
}

export function parseAndEstimate(text, ftp = null) {
  const workout_doc = parseWorkoutText(text)
  const metrics = estimateMetrics(workout_doc, ftp)
  return { workout_doc, ...metrics }
}

/** Mid power % for coloring a step bar. */
export function stepIntensityPct(step, ftp = null) {
  const range = stepIntensityRange(step, ftp)
  return (range.from + range.to) / 2
}

/** From/to intensity as % of FTP (or HR-ish percent for coloring). */
export function stepIntensityRange(step, ftp = null) {
  const t = step?.target
  if (!t) return { from: 50, to: 50 }
  if (t.type === 'freeride') return { from: 55, to: 55 }
  if (t.type === 'percent') {
    const a = Number(t.from || 0)
    const b = Number(t.to ?? a)
    return { from: a, to: b }
  }
  if (t.type === 'watts') {
    const a = Number(t.from || 0)
    const b = Number(t.to ?? a)
    if (ftp && ftp > 0) {
      return { from: (a / ftp) * 100, to: (b / ftp) * 100 }
    }
    return { from: 90, to: 90 }
  }
  if (t.type === 'zone' && (t.kind || 'power') === 'power') {
    const zFrom = Math.max(1, Math.min(7, Number(t.from || 1)))
    const zTo = Math.max(1, Math.min(7, Number(t.to || zFrom)))
    const lo = zFrom === 1 ? 0 : POWER_ZONE_UPPER[zFrom - 2]
    const hi = zTo >= 7 ? 165 : POWER_ZONE_UPPER[zTo - 1]
    return { from: lo + 1, to: hi }
  }
  if (t.type === 'zone' && t.kind === 'hr') {
    const zFrom = Math.max(1, Math.min(7, Number(t.from || 1)))
    const zTo = Math.max(1, Math.min(7, Number(t.to || zFrom)))
    // Approximate HR zones as % for chart height only
    const hrUpper = [70, 80, 88, 94, 100, 106, 115]
    const lo = zFrom === 1 ? 50 : hrUpper[zFrom - 2]
    const hi = hrUpper[Math.min(6, zTo - 1)]
    return { from: lo, to: hi }
  }
  if (t.type === 'bpm') {
    return { from: 70, to: 85 }
  }
  const ifactor = intensityFactor(step, ftp)
  const mid = ifactor != null ? ifactor * 100 : 50
  return { from: mid, to: mid }
}

export function pctToWatts(pct, ftp) {
  if (!ftp || ftp <= 0 || pct == null) return null
  return Math.round((Number(pct) / 100) * Number(ftp))
}

export function formatClock(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  if (h) return `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}`
  return `${m}:${String(sec).padStart(2, '0')}`
}

/** Default power thresholds as % FTP for chart guides. */
export function defaultPowerThresholds(ftp = null) {
  const lines = [
    { pct: 55, label: 'Z2' },
    { pct: 75, label: 'Z3' },
    { pct: 90, label: 'Z4' },
    { pct: 100, label: 'FTP' },
    { pct: 120, label: 'Z6' },
  ]
  return lines.map((line) => ({
    ...line,
    watts: pctToWatts(line.pct, ftp),
  }))
}

export function zoneColorForPct(pct) {
  const p = Number(pct) || 0
  if (p <= 55) return ZONE_COLORS[0]
  if (p <= 75) return ZONE_COLORS[1]
  if (p <= 90) return ZONE_COLORS[2]
  if (p <= 105) return ZONE_COLORS[3]
  if (p <= 120) return ZONE_COLORS[4]
  if (p <= 150) return ZONE_COLORS[5]
  return ZONE_COLORS[6]
}

export { ZONE_COLORS, POWER_ZONE_UPPER, formatDuration as formatDurationToken }
