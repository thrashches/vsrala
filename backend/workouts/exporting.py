"""Export a workout to the same files Intervals.icu offers: ZWO, MRC, ERG, FIT."""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Optional
from xml.etree import ElementTree as ET

from profiles.zones import (
    HR_ZONE_NAMES,
    POWER_ZONE_UPPER_PCTS,
    default_hr_zones,
    default_power_zones,
    normalize_zones,
)
from workouts.intervals_syntax import parse_workout_text

# Friel power zone bounds as % FTP. Zone 7 is open-ended → 200%.
_ZONE_PCT_LOW = (0, 55, 75, 90, 105, 120, 150)
_ZONE_PCT_HIGH = POWER_ZONE_UPPER_PCTS + (200,)

_FIT_EPOCH = datetime(1989, 12, 31, tzinfo=timezone.utc)
_CRC_TABLE = (
    0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
    0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400,
)

# Garmin FIT: 0–1000 is % FTP, absolute watts are offset by 1000.
# Heart rate: 0–100 is % max HR, absolute bpm are offset by 100.
_FIT_POWER_ABS_OFFSET = 1000
_FIT_HR_ABS_OFFSET = 100

_NAME_SIZE = 64
_NOTES_SIZE = 128
_STEP_NAME_SIZE = 64

FORMATS = ('zwo', 'mrc', 'erg', 'fit')


class WorkoutExportError(ValueError):
    """Workout cannot be written in the requested format."""


@dataclass
class AthleteContext:
    ftp: Optional[int] = None
    max_hr: Optional[int] = None
    power_zones: Optional[list[dict[str, Any]]] = None
    hr_zones: Optional[list[dict[str, Any]]] = None


@dataclass
class ResolvedStep:
    seconds: Optional[int]
    distance_m: Optional[float]
    open_ended: bool
    power_pct_low: Optional[float]
    power_pct_high: Optional[float]
    watts_low: Optional[int]
    watts_high: Optional[int]
    hr_bpm_low: Optional[int]
    hr_bpm_high: Optional[int]
    hr_pct_low: Optional[float]
    hr_pct_high: Optional[float]
    speed_low: Optional[float]
    speed_high: Optional[float]
    cadence_low: Optional[int]
    cadence_high: Optional[int]
    ramp: bool
    intensity: str
    name: str
    notes: str


@dataclass
class Block:
    name: str
    repeats: int
    steps: list[ResolvedStep] = field(default_factory=list)


def athlete_from_profile(user) -> AthleteContext:
    ftp = _positive_int(getattr(user, 'ftp', None))
    max_hr = _positive_int(getattr(user, 'max_heart_rate', None))
    power = normalize_zones(getattr(user, 'power_zones', None))
    if power is None and ftp:
        power = default_power_zones(ftp)
    hr = normalize_zones(getattr(user, 'hr_zones', None), names=HR_ZONE_NAMES)
    if hr is None and max_hr:
        hr = default_hr_zones(max_hr)
    return AthleteContext(ftp=ftp, max_hr=max_hr, power_zones=power, hr_zones=hr)


def export_workout(
    fmt: str,
    name: str,
    description: str,
    athlete: Optional[AthleteContext] = None,
) -> tuple[str, bytes, str]:
    """Return (filename, body, content_type)."""
    fmt = (fmt or '').lower()
    if fmt not in FORMATS:
        raise WorkoutExportError('Неизвестный формат')
    athlete = athlete or AthleteContext()
    title = (name or '').strip() or 'Тренировка'
    doc = parse_workout_text(description or '')
    blocks = _resolve(doc, athlete)
    if not blocks or not any(block.steps for block in blocks):
        raise WorkoutExportError('В тренировке нет шагов')
    filename = _download_filename(title, fmt)
    if fmt == 'zwo':
        body = _export_zwo(title, description or '', blocks)
        return filename, body, 'application/xml'
    if fmt == 'mrc':
        body = _export_course(blocks, athlete, title, filename, percent=True)
        return filename, body, 'text/plain; charset=utf-8'
    if fmt == 'erg':
        body = _export_course(blocks, athlete, title, filename, percent=False)
        return filename, body, 'text/plain; charset=utf-8'
    body = _export_fit(title, blocks, athlete)
    return filename, body, 'application/octet-stream'


def _positive_int(value) -> Optional[int]:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _round_half_up(value: float) -> int:
    return int(value + 0.5) if value >= 0 else int(value - 0.5)


def _download_filename(name: str, ext: str) -> str:
    cleaned = ''.join(ch if ch not in '\\/:*?"<>|\r\n\t' else ' ' for ch in name)
    cleaned = ' '.join(cleaned.split()).strip() or 'workout'
    return f'{cleaned[:80]}.{ext}'


def _section_role(name: str) -> str:
    folded = (name or '').casefold()
    if 'warm' in folded or 'размин' in folded:
        return 'warmup'
    if 'cool' in folded or 'замин' in folded:
        return 'cooldown'
    return 'active'


def _zone_percent(z_from: int, z_to: int) -> tuple[float, float]:
    z_from = min(7, max(1, z_from))
    z_to = min(7, max(1, z_to))
    if z_to < z_from:
        z_from, z_to = z_to, z_from
    return float(_ZONE_PCT_LOW[z_from - 1]), float(_ZONE_PCT_HIGH[z_to - 1])


def _zone_absolute(zones: list[dict[str, Any]], z_from: int, z_to: int, open_cap: int) -> tuple[int, int]:
    z_from = min(7, max(1, z_from))
    z_to = min(7, max(1, z_to))
    if z_to < z_from:
        z_from, z_to = z_to, z_from
    lo = int(zones[z_from - 1]['min'])
    hi_raw = zones[z_to - 1].get('max')
    hi = open_cap if hi_raw is None else int(hi_raw)
    if hi < lo:
        hi = lo
    return lo, hi


def _targets_of(step: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    target = step.get('target')
    if isinstance(target, dict):
        found.append(target)
    for extra in step.get('extra_targets') or []:
        if isinstance(extra, dict):
            found.append(extra)
    return found


def _pace_mps(token: str, unit: str) -> Optional[float]:
    parts = str(token).split(':')
    if len(parts) != 2:
        return None
    try:
        seconds = int(parts[0]) * 60 + int(parts[1])
    except ValueError:
        return None
    if seconds <= 0:
        return None
    meters = {
        'km': 1000.0,
        'mi': 1609.344,
        '100m': 100.0,
        '100y': 91.44,
        '500m': 500.0,
        '400m': 400.0,
        '250m': 250.0,
    }.get(unit or 'km', 1000.0)
    return meters / seconds


def _distance_meters(duration: dict[str, Any]) -> Optional[float]:
    try:
        value = float(duration.get('value') or 0)
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    unit = (duration.get('unit') or 'mtr').lower()
    factor = {'mtr': 1.0, 'km': 1000.0, 'mi': 1609.344, 'yrd': 0.9144}.get(unit)
    if factor is None:
        return None
    return value * factor


def _step_power(step: dict[str, Any], athlete: AthleteContext) -> tuple[
    Optional[float], Optional[float], Optional[int], Optional[int],
]:
    """Return power_pct_low/high and watts_low/high."""
    pct_lo = pct_hi = None
    watts_lo = watts_hi = None
    for target in _targets_of(step):
        kind = target.get('type')
        if kind == 'percent' and (target.get('kind') or 'power') == 'power':
            pct_lo = float(target.get('from') or 0)
            pct_hi = float(target.get('to') if target.get('to') is not None else pct_lo)
            if athlete.ftp:
                watts_lo = _round_half_up(pct_lo / 100.0 * athlete.ftp)
                watts_hi = _round_half_up(pct_hi / 100.0 * athlete.ftp)
            return pct_lo, pct_hi, watts_lo, watts_hi
        if kind == 'watts':
            watts_lo = int(target.get('from') or 0)
            watts_hi = int(target.get('to') if target.get('to') is not None else watts_lo)
            if athlete.ftp:
                pct_lo = 100.0 * watts_lo / athlete.ftp
                pct_hi = 100.0 * watts_hi / athlete.ftp
            return pct_lo, pct_hi, watts_lo, watts_hi
        if kind == 'zone' and (target.get('kind') or 'power') == 'power':
            z_from = int(target.get('from') or 1)
            z_to = int(target.get('to') or z_from)
            if athlete.power_zones:
                cap = _round_half_up((athlete.ftp or 0) * 2) or None
                lo_w, hi_w = _zone_absolute(
                    athlete.power_zones, z_from, z_to, cap or int(athlete.power_zones[-1]['min']),
                )
                watts_lo, watts_hi = lo_w, hi_w
                if athlete.ftp:
                    pct_lo = 100.0 * watts_lo / athlete.ftp
                    pct_hi = 100.0 * watts_hi / athlete.ftp
            else:
                pct_lo, pct_hi = _zone_percent(z_from, z_to)
            return pct_lo, pct_hi, watts_lo, watts_hi
    return None, None, None, None


def _step_hr(step: dict[str, Any], athlete: AthleteContext) -> tuple[
    Optional[int], Optional[int], Optional[float], Optional[float],
]:
    for target in _targets_of(step):
        kind = target.get('type')
        if kind == 'percent' and (target.get('kind') or '') == 'hr':
            pct_lo = float(target.get('from') or 0)
            pct_hi = float(target.get('to') if target.get('to') is not None else pct_lo)
            if athlete.max_hr:
                return (
                    _round_half_up(pct_lo / 100.0 * athlete.max_hr),
                    _round_half_up(pct_hi / 100.0 * athlete.max_hr),
                    pct_lo,
                    pct_hi,
                )
            return None, None, pct_lo, pct_hi
        if kind == 'bpm':
            lo = int(target.get('from') or 0)
            hi = int(target.get('to') if target.get('to') is not None else lo)
            return lo, hi, None, None
        if kind == 'zone' and target.get('kind') == 'hr':
            z_from = int(target.get('from') or 1)
            z_to = int(target.get('to') or z_from)
            if athlete.hr_zones:
                cap = athlete.max_hr or int(athlete.hr_zones[-1]['min'])
                lo, hi = _zone_absolute(athlete.hr_zones, z_from, z_to, cap)
                return lo, hi, None, None
    return None, None, None, None


def _step_speed(step: dict[str, Any]) -> tuple[Optional[float], Optional[float]]:
    for target in _targets_of(step):
        if target.get('type') != 'pace_abs':
            continue
        unit = target.get('unit') or 'km'
        low = _pace_mps(str(target.get('from') or ''), unit)
        high = _pace_mps(str(target.get('to') or target.get('from') or ''), unit)
        if low is None and high is None:
            return None, None
        # Slower pace is the lower speed. Garmin wants low <= high.
        speeds = [v for v in (low, high) if v is not None]
        return min(speeds), max(speeds)
    return None, None


def _intensity_for(role: str, repeats: int, index: int, count: int, powers: list[Optional[float]]) -> str:
    if repeats > 1 and count >= 2:
        known = [(i, p) for i, p in enumerate(powers) if p is not None]
        if known:
            rest_at = min(known, key=lambda item: item[1])[0]
            return 'rest' if index == rest_at else 'interval'
        return 'rest' if index == count - 1 else 'interval'
    if repeats > 1:
        return 'interval'
    if role == 'warmup':
        return 'warmup'
    if role == 'cooldown':
        return 'cooldown'
    return 'active'


def _default_name(intensity: str) -> str:
    return {
        'warmup': 'Разминка',
        'cooldown': 'Заминка',
        'interval': 'Интервал',
        'rest': 'Восстановление',
    }.get(intensity, '')


def _resolve(doc: dict[str, Any], athlete: AthleteContext) -> list[Block]:
    blocks: list[Block] = []
    for section in doc.get('sections') or []:
        raw_steps = [s for s in (section.get('steps') or []) if isinstance(s, dict)]
        if not raw_steps:
            continue
        repeats = max(1, int(section.get('repeats') or 1))
        role = _section_role(str(section.get('name') or ''))
        previews: list[Optional[float]] = []
        for raw in raw_steps:
            pct_lo, _, watts_lo, _ = _step_power(raw, athlete)
            if pct_lo is not None:
                previews.append(pct_lo)
            elif watts_lo is not None:
                previews.append(float(watts_lo))
            else:
                previews.append(None)
        block = Block(name=str(section.get('name') or ''), repeats=repeats)
        for index, raw in enumerate(raw_steps):
            intensity = _intensity_for(role, repeats, index, len(raw_steps), previews)
            cue = (raw.get('cue') or '').strip()
            name = cue or _default_name(intensity) or (block.name or 'Шаг')
            duration = raw.get('duration') or {}
            dtype = duration.get('type')
            seconds = int(duration['seconds']) if dtype == 'time' else None
            distance_m = _distance_meters(duration) if dtype == 'distance' else None
            pct_lo, pct_hi, watts_lo, watts_hi = _step_power(raw, athlete)
            hr_lo, hr_hi, hr_pct_lo, hr_pct_hi = _step_hr(raw, athlete)
            speed_lo, speed_hi = _step_speed(raw)
            cadence = raw.get('cadence') or {}
            cad_lo = cadence.get('from')
            cad_hi = cadence.get('to', cad_lo)
            block.steps.append(ResolvedStep(
                seconds=seconds if seconds and seconds > 0 else None,
                distance_m=distance_m,
                open_ended=dtype == 'lap',
                power_pct_low=pct_lo,
                power_pct_high=pct_hi if pct_hi is not None else pct_lo,
                watts_low=watts_lo,
                watts_high=watts_hi if watts_hi is not None else watts_lo,
                hr_bpm_low=hr_lo,
                hr_bpm_high=hr_hi if hr_hi is not None else hr_lo,
                hr_pct_low=hr_pct_lo,
                hr_pct_high=hr_pct_hi if hr_pct_hi is not None else hr_pct_lo,
                speed_low=speed_lo,
                speed_high=speed_hi,
                cadence_low=int(cad_lo) if cad_lo is not None else None,
                cadence_high=int(cad_hi) if cad_hi is not None else None,
                ramp=raw.get('type') == 'ramp',
                intensity=intensity,
                name=name[:80],
                notes=cue[:200],
            ))
        blocks.append(block)
    return blocks


def _timeline_seconds(step: ResolvedStep) -> int:
    if step.seconds:
        return step.seconds
    if step.distance_m:
        speed = None
        if step.speed_low and step.speed_high:
            speed = (step.speed_low + step.speed_high) / 2
        elif step.speed_low:
            speed = step.speed_low
        speed = speed or (30_000 / 3600)
        return max(1, _round_half_up(step.distance_m / speed))
    if step.open_ended:
        return 300
    return 0


def _mid(low: float, high: float) -> float:
    return (low + high) / 2


def _export_zwo(title: str, description: str, blocks: list[Block]) -> bytes:
    root = ET.Element('workout_file')
    ET.SubElement(root, 'author').text = 'VSRALA'
    ET.SubElement(root, 'name').text = title
    if description.strip():
        ET.SubElement(root, 'description').text = description.strip()
    ET.SubElement(root, 'sportType').text = _sport_name(blocks)
    workout = ET.SubElement(root, 'workout')
    clock = 0
    for block in blocks:
        if _as_intervals_t(block):
            clock = _append_intervals_t(workout, block, clock)
            continue
        for _ in range(block.repeats):
            for step in block.steps:
                clock = _append_zwo_step(workout, step, clock)
    buf = BytesIO()
    ET.ElementTree(root).write(buf, encoding='utf-8', xml_declaration=True)
    return buf.getvalue()


def _sport_name(blocks: list[Block]) -> str:
    has_power = False
    has_pace = False
    for block in blocks:
        for step in block.steps:
            if step.power_pct_low is not None or step.watts_low is not None:
                has_power = True
            if step.speed_low is not None:
                has_pace = True
    if has_pace and not has_power:
        return 'run'
    return 'bike'


def _as_intervals_t(block: Block) -> bool:
    if block.repeats < 2 or len(block.steps) != 2:
        return False
    for step in block.steps:
        if step.ramp or step.open_ended or step.distance_m or not step.seconds:
            return False
        if step.power_pct_low is None and step.watts_low is None:
            return False
    return True


def _power_fraction(step: ResolvedStep) -> Optional[tuple[float, float]]:
    if step.power_pct_low is None:
        return None
    high = step.power_pct_high if step.power_pct_high is not None else step.power_pct_low
    return step.power_pct_low / 100.0, high / 100.0


def _fmt_frac(value: float) -> str:
    return f'{value:.2f}'


def _cadence_attrs(step: ResolvedStep, resting: bool = False) -> dict[str, str]:
    if step.cadence_low is None:
        return {}
    high = step.cadence_high if step.cadence_high is not None else step.cadence_low
    if resting:
        if step.cadence_low == high:
            return {'CadenceResting': str(step.cadence_low)}
        return {
            'CadenceRestingLow': str(min(step.cadence_low, high)),
            'CadenceRestingHigh': str(max(step.cadence_low, high)),
        }
    if step.cadence_low == high:
        return {'Cadence': str(step.cadence_low)}
    return {
        'CadenceLow': str(min(step.cadence_low, high)),
        'CadenceHigh': str(max(step.cadence_low, high)),
    }


def _append_textevent(parent, clock: int, message: str) -> None:
    text = (message or '').strip()
    if not text:
        return
    ET.SubElement(parent, 'textevent', {
        'timeoffset': str(clock),
        'message': text[:120],
    })


def _append_intervals_t(workout, block: Block, clock: int) -> int:
    on, off = block.steps
    on_power = _power_fraction(on)
    off_power = _power_fraction(off)
    attrs = {
        'Repeat': str(block.repeats),
        'OnDuration': str(on.seconds or 0),
        'OffDuration': str(off.seconds or 0),
        'OnPower': _fmt_frac(_mid(*on_power) if on_power else 0.5),
        'OffPower': _fmt_frac(_mid(*off_power) if off_power else 0.5),
    }
    attrs.update(_cadence_attrs(on))
    if off.cadence_low is not None:
        high = off.cadence_high if off.cadence_high is not None else off.cadence_low
        if off.cadence_low == high:
            attrs['CadenceResting'] = str(off.cadence_low)
    node = ET.SubElement(workout, 'IntervalsT', attrs)
    if on.notes:
        _append_textevent(node, clock, on.notes)
    return clock + block.repeats * ((on.seconds or 0) + (off.seconds or 0))


def _append_zwo_step(workout, step: ResolvedStep, clock: int) -> int:
    duration = _timeline_seconds(step)
    if duration <= 0:
        return clock
    power = _power_fraction(step)
    attrs: dict[str, str] = {'Duration': str(duration)}
    attrs.update(_cadence_attrs(step))
    if power is None:
        tag = 'FreeRide'
    elif step.intensity == 'warmup':
        tag = 'Warmup'
        attrs['PowerLow'] = _fmt_frac(power[0] if step.ramp else _mid(*power))
        attrs['PowerHigh'] = _fmt_frac(power[1] if step.ramp else _mid(*power))
    elif step.intensity == 'cooldown':
        tag = 'Cooldown'
        attrs['PowerLow'] = _fmt_frac(power[0] if step.ramp else _mid(*power))
        attrs['PowerHigh'] = _fmt_frac(power[1] if step.ramp else _mid(*power))
    elif step.ramp:
        tag = 'Ramp'
        attrs['PowerLow'] = _fmt_frac(power[0])
        attrs['PowerHigh'] = _fmt_frac(power[1])
    else:
        tag = 'SteadyState'
        attrs['Power'] = _fmt_frac(_mid(power[0], power[1]))
    node = ET.SubElement(workout, tag, attrs)
    label = step.notes or (step.name if tag == 'FreeRide' else '')
    if tag == 'FreeRide' and step.watts_low is not None and power is None:
        high = step.watts_high if step.watts_high is not None else step.watts_low
        watts = f'{step.watts_low} Вт' if step.watts_low == high else f'{step.watts_low}–{high} Вт'
        label = f'{label} {watts}'.strip()
    _append_textevent(node, clock, label)
    return clock + duration


def _export_course(
    blocks: list[Block],
    athlete: AthleteContext,
    title: str,
    filename: str,
    *,
    percent: bool,
) -> bytes:
    points: list[tuple[float, float]] = []
    texts: list[tuple[float, str]] = []
    clock = 0
    previous: Optional[float] = None
    for block in blocks:
        for _ in range(block.repeats):
            for step in block.steps:
                duration = _timeline_seconds(step)
                if duration <= 0:
                    continue
                value = _course_value(step, percent=percent)
                if value is None:
                    if previous is None:
                        if percent:
                            value = (50.0, 50.0)
                        elif athlete.ftp:
                            half = _round_half_up(athlete.ftp * 0.5)
                            value = (float(half), float(half))
                        else:
                            raise WorkoutExportError(
                                'Для ERG нужен FTP в настройках: ватты считаются от него.'
                                if not percent else
                                'Для MRC нужен FTP в настройках, чтобы перевести ватты в проценты.'
                            )
                    else:
                        value = (previous, previous)
                low, high = value
                start = clock / 60.0
                end = (clock + duration) / 60.0
                if step.ramp and low != high:
                    points.append((start, low))
                    points.append((end, high))
                    previous = high
                else:
                    mid = _mid(low, high)
                    points.append((start, mid))
                    points.append((end, mid))
                    previous = mid
                if step.name:
                    texts.append((start, step.name))
                clock += duration
    if not points:
        raise WorkoutExportError('В тренировке нет шагов с длительностью')
    kind = 'PERCENT' if percent else 'WATTS'
    lines = [
        '[COURSE HEADER]',
        'VERSION = 2',
        'UNITS = ENGLISH',
        f'DESCRIPTION = {_one_line(title)}',
        f'FILE NAME = {filename}',
    ]
    if athlete.ftp and not percent:
        lines.append(f'FTP = {athlete.ftp}')
    lines.append(f'MINUTES {kind}')
    lines.append('[END COURSE HEADER]')
    lines.append('[COURSE DATA]')
    for minute, value in points:
        rendered = _fmt_percent(value) if percent else str(_round_half_up(value))
        lines.append(f'{minute:.2f}\t{rendered}')
    lines.append('[END COURSE DATA]')
    if texts:
        lines.append('[COURSE TEXT]')
        for minute, message in texts:
            lines.append(f'{minute:.2f}\t{_one_line(message)}')
        lines.append('[END COURSE TEXT]')
    return ('\r\n'.join(lines) + '\r\n').encode('utf-8')


def _one_line(text: str) -> str:
    return ' '.join((text or '').split())


def _fmt_percent(value: float) -> str:
    rounded = round(value, 1)
    if abs(rounded - round(rounded)) < 0.05:
        return str(int(round(rounded)))
    return f'{rounded:.1f}'


def _course_value(step: ResolvedStep, *, percent: bool) -> Optional[tuple[float, float]]:
    if percent:
        if step.power_pct_low is not None:
            high = step.power_pct_high if step.power_pct_high is not None else step.power_pct_low
            return float(step.power_pct_low), float(high)
        if step.watts_low is not None:
            raise WorkoutExportError(
                'Для MRC нужен FTP в настройках, чтобы перевести ватты в проценты.',
            )
        return None
    if step.watts_low is not None:
        high = step.watts_high if step.watts_high is not None else step.watts_low
        return float(step.watts_low), float(high)
    if step.power_pct_low is not None:
        raise WorkoutExportError('Для ERG нужен FTP в настройках: ватты считаются от него.')
    return None


def _export_fit(title: str, blocks: list[Block], athlete: AthleteContext) -> bytes:
    writer = _FitWriter()
    now = int((datetime.now(timezone.utc) - _FIT_EPOCH).total_seconds())
    serial = zlib.crc32(f'{title}:{now}'.encode()) or 1
    writer.define(0, 0, (
        (0, 1, 0x00),
        (1, 2, 0x84),
        (2, 2, 0x84),
        (3, 4, 0x8C),
        (4, 4, 0x86),
    ))
    writer.record(0, (
        struct.pack('<B', 5)  # file type: workout
        + struct.pack('<H', 1)  # manufacturer: garmin
        + struct.pack('<H', 0)
        + struct.pack('<I', serial & 0xFFFFFFFF)
        + struct.pack('<I', now & 0xFFFFFFFF)
    ))

    steps = _fit_steps(blocks)
    name = _fit_str(title, _NAME_SIZE)
    writer.define(1, 26, (
        (4, 1, 0x00),
        (6, 2, 0x84),
        (8, _NAME_SIZE, 0x07),
    ))
    sport = 1 if _sport_name(blocks) == 'run' else 2
    writer.record(1, struct.pack('<BH', sport, len(steps)) + name)

    plain_fields = (
        (254, 2, 0x84),
        (0, _STEP_NAME_SIZE, 0x07),
        (1, 1, 0x00),
        (2, 4, 0x86),
        (3, 1, 0x00),
        (4, 4, 0x86),
        (5, 4, 0x86),
        (6, 4, 0x86),
        (7, 1, 0x00),
        (8, _NOTES_SIZE, 0x07),
    )
    secondary_fields = plain_fields + (
        (19, 1, 0x00),
        (20, 4, 0x86),
        (21, 4, 0x86),
        (22, 4, 0x86),
    )
    defined_plain = False
    defined_secondary = False
    for index, step, repeat in steps:
        secondary = _secondary_target(step) if step is not None else None
        if secondary is None:
            if not defined_plain:
                writer.define(2, 27, plain_fields)
                defined_plain = True
            local = 2
        else:
            if not defined_secondary:
                writer.define(3, 27, secondary_fields)
                defined_secondary = True
            local = 3
        writer.record(local, _fit_step_payload(index, step, repeat, secondary))
    return writer.finish()


def _fit_steps(blocks: list[Block]) -> list[tuple[int, Optional[ResolvedStep], Optional[tuple[int, int]]]]:
    """List of (message_index, step or None, repeat (from_index, count) or None)."""
    planned: list[tuple[Optional[ResolvedStep], Optional[tuple[int, int]]]] = []
    for block in blocks:
        start = len(planned)
        for step in block.steps:
            for piece in _expand_ramp(step):
                planned.append((piece, None))
        if block.repeats > 1 and len(planned) > start:
            planned.append((None, (start, block.repeats)))
    return [(index, step, repeat) for index, (step, repeat) in enumerate(planned)]


def _expand_ramp(step: ResolvedStep) -> list[ResolvedStep]:
    if not step.ramp or not step.seconds or step.seconds < 45:
        return [step]
    low, high = _ramp_ends(step)
    if low is None or high is None or abs(low - high) < 0.5:
        return [step]
    pieces = max(2, min(12, step.seconds // 30))
    base, extra = divmod(step.seconds, pieces)
    out: list[ResolvedStep] = []
    for i in range(pieces):
        dur = base + (1 if i < extra else 0)
        # Value at the middle of the slice, so the staircase follows the ramp.
        t = (i + 0.5) / pieces
        value = low + (high - low) * t
        out.append(_step_at_power(step, dur, value))
    return out


def _ramp_ends(step: ResolvedStep) -> tuple[Optional[float], Optional[float]]:
    if step.watts_low is not None and step.watts_high is not None:
        return float(step.watts_low), float(step.watts_high)
    if step.power_pct_low is not None and step.power_pct_high is not None:
        return step.power_pct_low, step.power_pct_high
    if step.hr_bpm_low is not None and step.hr_bpm_high is not None:
        return float(step.hr_bpm_low), float(step.hr_bpm_high)
    return None, None


def _step_at_power(step: ResolvedStep, seconds: int, value: float) -> ResolvedStep:
    """Copy of a ramp slice with a single target at `value` (watts, % or bpm)."""
    pct_lo = pct_hi = step.power_pct_low
    watts_lo = watts_hi = step.watts_low
    hr_lo = hr_hi = step.hr_bpm_low
    if step.watts_low is not None:
        watts = _round_half_up(value)
        watts_lo = watts_hi = watts
        if step.power_pct_low is not None and step.watts_low:
            pct_lo = pct_hi = step.power_pct_low * (watts / step.watts_low)
    elif step.power_pct_low is not None:
        pct_lo = pct_hi = value
        watts_lo = watts_hi = None
    elif step.hr_bpm_low is not None:
        hr_lo = hr_hi = _round_half_up(value)
    return ResolvedStep(
        seconds=seconds,
        distance_m=None,
        open_ended=False,
        power_pct_low=pct_lo,
        power_pct_high=pct_hi,
        watts_low=watts_lo,
        watts_high=watts_hi,
        hr_bpm_low=hr_lo,
        hr_bpm_high=hr_hi,
        hr_pct_low=step.hr_pct_low,
        hr_pct_high=step.hr_pct_high,
        speed_low=step.speed_low,
        speed_high=step.speed_high,
        cadence_low=step.cadence_low,
        cadence_high=step.cadence_high,
        ramp=False,
        intensity=step.intensity,
        name=step.name,
        notes=step.notes,
    )


def _secondary_target(step: ResolvedStep) -> Optional[tuple[int, int, int]]:
    """Return (type, low, high) for a secondary target, or None."""
    has_power = step.power_pct_low is not None or step.watts_low is not None
    has_hr = step.hr_bpm_low is not None or step.hr_pct_low is not None
    has_speed = step.speed_low is not None
    primary_taken = has_power or has_hr or has_speed
    if step.cadence_low is not None and primary_taken:
        high = step.cadence_high if step.cadence_high is not None else step.cadence_low
        return 3, int(step.cadence_low), int(high)
    if has_power and has_hr:
        hr = _fit_hr_pair(step)
        if hr is not None:
            return 1, hr[0], hr[1]
    return None


def _fit_power_pair(step: ResolvedStep) -> Optional[tuple[int, int]]:
    if step.watts_low is None and step.power_pct_low is None:
        return None
    def encode(watts: Optional[int], pct: Optional[float]) -> int:
        if watts is not None:
            return max(0, watts) + _FIT_POWER_ABS_OFFSET
        return min(1000, max(0, _round_half_up(pct or 0)))
    low = encode(step.watts_low, step.power_pct_low)
    high = encode(
        step.watts_high if step.watts_high is not None else step.watts_low,
        step.power_pct_high if step.power_pct_high is not None else step.power_pct_low,
    )
    return min(low, high), max(low, high)


def _fit_hr_pair(step: ResolvedStep) -> Optional[tuple[int, int]]:
    if step.hr_bpm_low is None and step.hr_pct_low is None:
        return None
    def encode(bpm: Optional[int], pct: Optional[float]) -> int:
        if bpm is not None:
            return max(0, bpm) + _FIT_HR_ABS_OFFSET
        return min(100, max(0, _round_half_up(pct or 0)))
    low = encode(step.hr_bpm_low, step.hr_pct_low)
    high = encode(
        step.hr_bpm_high if step.hr_bpm_high is not None else step.hr_bpm_low,
        step.hr_pct_high if step.hr_pct_high is not None else step.hr_pct_low,
    )
    return min(low, high), max(low, high)


def _fit_speed_pair(step: ResolvedStep) -> Optional[tuple[int, int]]:
    if step.speed_low is None:
        return None
    high = step.speed_high if step.speed_high is not None else step.speed_low
    low_raw = _round_half_up(min(step.speed_low, high) * 1000)
    high_raw = _round_half_up(max(step.speed_low, high) * 1000)
    return max(0, low_raw), max(0, high_raw)


_INTENSITY = {
    'active': 0,
    'rest': 1,
    'warmup': 2,
    'cooldown': 3,
    'interval': 5,
}


def _fit_step_payload(index, step, repeat, secondary) -> bytes:
    if repeat is not None:
        from_index, count = repeat
        name = _fit_str('', _STEP_NAME_SIZE)
        notes = _fit_str('', _NOTES_SIZE)
        body = struct.pack('<H', index) + name
        body += struct.pack('<B', 6)  # repeat_until_steps_cmplt
        body += struct.pack('<I', from_index)
        body += struct.pack('<B', 2)  # target open
        body += struct.pack('<I', count)
        body += struct.pack('<II', 0, 0)
        body += struct.pack('<B', 0)
        body += notes
        return body
    assert step is not None
    if step.distance_m and not step.seconds:
        duration_type = 1
        duration_value = min(0xFFFFFFFF, _round_half_up(step.distance_m * 100))
    elif step.open_ended and not step.seconds:
        duration_type = 5
        duration_value = 0
    else:
        duration_type = 0
        duration_value = max(0, (step.seconds or 0) * 1000)

    power = _fit_power_pair(step)
    hr = _fit_hr_pair(step)
    speed = _fit_speed_pair(step)
    if power is not None:
        target_type = 4
        low, high = power
    elif hr is not None:
        target_type = 1
        low, high = hr
    elif speed is not None:
        target_type = 0
        low, high = speed
    elif step.cadence_low is not None:
        target_type = 3
        high_cad = step.cadence_high if step.cadence_high is not None else step.cadence_low
        low, high = int(step.cadence_low), int(high_cad)
    else:
        target_type = 2
        low, high = 0, 0

    body = struct.pack('<H', index)
    body += _fit_str(step.name, _STEP_NAME_SIZE)
    body += struct.pack('<B', duration_type)
    body += struct.pack('<I', duration_value)
    body += struct.pack('<B', target_type)
    body += struct.pack('<I', 0)  # 0 → custom range
    body += struct.pack('<II', low, high)
    body += struct.pack('<B', _INTENSITY.get(step.intensity, 0))
    body += _fit_str(step.notes, _NOTES_SIZE)
    if secondary is not None:
        sec_type, sec_lo, sec_hi = secondary
        body += struct.pack('<B', sec_type)
        body += struct.pack('<I', 0)
        body += struct.pack('<II', min(sec_lo, sec_hi), max(sec_lo, sec_hi))
    return body


def _fit_str(text: str, size: int) -> bytes:
    raw = (text or '').replace('\x00', '').encode('utf-8')[: size - 1]
    return raw + b'\x00' * (size - len(raw))


class _FitWriter:
    def __init__(self) -> None:
        self._buf = bytearray()

    def define(self, local: int, global_num: int, fields: tuple[tuple[int, int, int], ...]) -> None:
        self._buf.append(0x40 | (local & 0x0F))
        self._buf.append(0)
        self._buf.append(0)
        self._buf += struct.pack('<H', global_num)
        self._buf.append(len(fields))
        for num, size, base in fields:
            self._buf.append(num & 0xFF)
            self._buf.append(size & 0xFF)
            self._buf.append(base & 0xFF)

    def record(self, local: int, payload: bytes) -> None:
        self._buf.append(local & 0x0F)
        self._buf += payload

    def finish(self) -> bytes:
        data = bytes(self._buf)
        header = bytearray(12)
        header[0] = 14
        header[1] = 0x20
        struct.pack_into('<H', header, 2, 2132)
        struct.pack_into('<I', header, 4, len(data))
        header[8:12] = b'.FIT'
        header += struct.pack('<H', _crc16(header))
        return bytes(header) + data + struct.pack('<H', _crc16(data))


def _crc16(data: bytes, crc: int = 0) -> int:
    for byte in data:
        tmp = _CRC_TABLE[crc & 0xF]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _CRC_TABLE[byte & 0xF]
        tmp = _CRC_TABLE[crc & 0xF]
        crc = (crc >> 4) & 0x0FFF
        crc = crc ^ tmp ^ _CRC_TABLE[(byte >> 4) & 0xF]
    return crc & 0xFFFF
