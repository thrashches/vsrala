import { useMemo } from 'react'
import { createPortal } from 'react-dom'
import { stepIntensityRange, zoneColorForPct } from '../lib/intervalsSyntax'

function expandSteps(doc) {
  const items = []
  for (const section of doc?.sections || []) {
    const repeats = Math.max(1, Number(section.repeats || 1))
    for (let r = 0; r < repeats; r += 1) {
      for (const step of section.steps || []) {
        items.push(step)
      }
    }
  }
  return items
}

function stepSeconds(step) {
  return step?.duration?.type === 'time' ? Number(step.duration.seconds || 0) : 0
}

/**
 * Compact Intervals-like workout sparkline for calendar hover.
 * Uses project zone/brand palette.
 */
export function WorkoutSparkline({
  workoutDoc,
  ftp = null,
  plannedLoad = null,
  name = '',
  className = '',
}) {
  const steps = useMemo(() => expandSteps(workoutDoc), [workoutDoc])
  const total = steps.reduce((sum, s) => sum + Math.max(stepSeconds(s), 1), 0) || 1

  let maxPct = 110
  for (const step of steps) {
    const range = stepIntensityRange(step, ftp)
    maxPct = Math.max(maxPct, range.from, range.to)
  }
  maxPct = Math.min(160, Math.ceil(maxPct / 10) * 10)

  let cursor = 0

  return (
    <div className={`overflow-hidden rounded border border-gray-200 bg-white shadow-lg ${className}`}>
      <div className="space-y-0.5 px-1.5 pt-1.5 text-center">
        {name ? (
          <div className="truncate text-[10px] font-semibold leading-tight text-ink">{name}</div>
        ) : null}
        <div className="text-[11px] font-semibold text-ink">
          {plannedLoad != null ? `Нагр. ${Math.round(Number(plannedLoad))}` : 'Тренировка'}
        </div>
      </div>
      <div className="relative mx-1 mb-1.5 mt-1 h-14">
        <div
          className="pointer-events-none absolute inset-x-0 border-t border-dashed border-gray-300"
          style={{ bottom: `${(100 / maxPct) * 100}%` }}
        />
        <div className="absolute inset-0 flex items-stretch">
          {steps.map((step, index) => {
            const secs = Math.max(stepSeconds(step), 1)
            const widthPct = (secs / total) * 100
            cursor += secs
            const range = stepIntensityRange(step, ftp)
            const lo = Math.min(range.from, range.to)
            const hi = Math.max(range.from, range.to)
            const mid = (lo + hi) / 2
            const color = zoneColorForPct(mid)
            const isRamp = step?.type === 'ramp'
            const hasRange = Math.abs(range.from - range.to) > 0.5 && !isRamp
            const loH = (lo / maxPct) * 100
            const hiH = (hi / maxPct) * 100

            return (
              <div
                key={`sp-${index}-${cursor}`}
                className="relative h-full"
                style={{ width: `${widthPct}%` }}
              >
                {isRamp ? (
                  <div
                    className="absolute inset-0"
                    style={{
                      background: `linear-gradient(90deg, ${zoneColorForPct(range.from)}, ${zoneColorForPct(range.to)})`,
                      clipPath: `polygon(0 ${100 - (range.from / maxPct) * 100}%, 100% ${100 - (range.to / maxPct) * 100}%, 100% 100%, 0 100%)`,
                      opacity: 0.9,
                    }}
                  />
                ) : hasRange ? (
                  <>
                    <div
                      className="absolute inset-x-0 bottom-0"
                      style={{ height: `${Math.max(loH, 2)}%`, background: color, opacity: 0.9 }}
                    />
                    <div
                      className="absolute inset-x-0"
                      style={{
                        bottom: `${loH}%`,
                        height: `${Math.max(hiH - loH, 2)}%`,
                        background: color,
                        opacity: 0.45,
                      }}
                    />
                  </>
                ) : (
                  <div
                    className="absolute inset-x-0 bottom-0"
                    style={{ height: `${Math.max(hiH, 2)}%`, background: color, opacity: 0.9 }}
                  />
                )}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

export default function PlannedWorkoutHoverPreview({
  open,
  anchorRect,
  workoutDoc,
  ftp = null,
  plannedLoad = null,
  name = '',
}) {
  if (!open || !anchorRect || typeof document === 'undefined') return null

  const width = 148
  let left = anchorRect.left + anchorRect.width / 2 - width / 2
  left = Math.max(8, Math.min(left, window.innerWidth - width - 8))
  const bottom = Math.max(8, window.innerHeight - anchorRect.top + 6)

  return createPortal(
    <div
      className="pointer-events-none fixed z-[90]"
      style={{ left, bottom, width }}
    >
      <WorkoutSparkline
        workoutDoc={workoutDoc}
        ftp={ftp}
        plannedLoad={plannedLoad}
        name={name}
      />
    </div>,
    document.body,
  )
}
