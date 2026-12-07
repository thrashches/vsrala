"""Intervals.icu workout text parser / serializer and load estimation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

from profiles.zones import POWER_ZONE_UPPER_PCTS

# Midpoints of Friel power zones as % FTP (Z7 open-ended → 165%).
_ZONE_MID_PCTS: tuple[float, ...] = (
    POWER_ZONE_UPPER_PCTS[0] / 2,  # Z1: 0–55 → 27.5
    (POWER_ZONE_UPPER_PCTS[0] + POWER_ZONE_UPPER_PCTS[1]) / 2,  # 65
    (POWER_ZONE_UPPER_PCTS[1] + POWER_ZONE_UPPER_PCTS[2]) / 2,  # 82.5
    (POWER_ZONE_UPPER_PCTS[2] + POWER_ZONE_UPPER_PCTS[3]) / 2,  # 97.5
    (POWER_ZONE_UPPER_PCTS[3] + POWER_ZONE_UPPER_PCTS[4]) / 2,  # 112.5
    (POWER_ZONE_UPPER_PCTS[4] + POWER_ZONE_UPPER_PCTS[5]) / 2,  # 135
    165.0,  # Z7
)


class WorkoutSyntaxError(ValueError):
    """Raised when workout text cannot be parsed."""


_DURATION_RE = re.compile(
    r'^(?:'
    r'(?:(?P<h>\d+)\s*h)?'
    r'(?:(?P<m>\d+)\s*m)?'
    r'(?:(?P<s>\d+)\s*s)?'
    r'|(?P<mmss>(?:\d+:)?\d{1,2}:\d{2})'
    r'|(?P<minq>\d+)\s*\'(?:(?P<secq>\d+)\s*")?'
    r'|(?P<seconly>\d+)\s*"'
    r')$',
    re.IGNORECASE,
)
_DISTANCE_RE = re.compile(
    r'^(?P<val>\d+(?:\.\d+)?)\s*(?P<unit>mtr|km|mi|yrd|yd)$',
    re.IGNORECASE,
)
_REPEAT_HEADER_RE = re.compile(
    r'^(?P<name>.*?)\s+(?P<count>\d+)\s*[xх]\s*$',
    re.IGNORECASE,
)
_STANDALONE_REPEAT_RE = re.compile(r'^(?P<count>\d+)\s*[xх]\s*$', re.IGNORECASE)
_ZONE_RE = re.compile(
    r'^Z(?P<from>\d)(?:\s*-\s*Z?(?P<to>\d))?(?:\s+(?P<kind>HR|pace))?$',
    re.IGNORECASE,
)
_PCT_RE = re.compile(
    r'^(?P<a>\d+(?:\.\d+)?)(?:%?\s*-\s*(?P<b>\d+(?:\.\d+)?))?%'
    r'(?:\s+(?P<kind>power|HR|pace|LTHR))?$',
    re.IGNORECASE,
)
_WATTS_RE = re.compile(
    r'^(?P<a>\d+)(?:\s*-\s*(?P<b>\d+))?\s*w(?:atts?)?$',
    re.IGNORECASE,
)
_BPM_RE = re.compile(
    r'^(?P<a>\d+)(?:\s*-\s*(?P<b>\d+))?\s*bpm$',
    re.IGNORECASE,
)
_PACE_ABS_RE = re.compile(
    r'^(?P<a>\d+:\d{2})(?:\s*-\s*(?P<b>\d+:\d{2}))?'
    r'(?:/(?P<unit>km|mi|100m|100y|500m|400m|250m))?\s+pace$',
    re.IGNORECASE,
)
_CADENCE_RE = re.compile(
    r'^(?P<a>\d+)(?:\s*-\s*(?P<b>\d+))?\s*rpm$',
    re.IGNORECASE,
)
_RAMP_RE = re.compile(r'^ramp$', re.IGNORECASE)
_FREERIDE_RE = re.compile(r'^freeride$', re.IGNORECASE)


def _parse_duration_token(token: str) -> Optional[int]:
    token = token.strip()
    m = _DURATION_RE.match(token)
    if not m:
        return None
    if m.group('mmss'):
        parts = [int(p) for p in m.group('mmss').split(':')]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if m.group('minq') is not None:
        return int(m.group('minq')) * 60 + int(m.group('secq') or 0)
    if m.group('seconly') is not None:
        return int(m.group('seconly'))
    h = int(m.group('h') or 0)
    mi = int(m.group('m') or 0)
    s = int(m.group('s') or 0)
    if h == 0 and mi == 0 and s == 0:
        return None
    return h * 3600 + mi * 60 + s


def _parse_distance_token(token: str) -> Optional[dict[str, Any]]:
    m = _DISTANCE_RE.match(token.strip())
    if not m:
        return None
    unit = m.group('unit').lower()
    if unit == 'yd':
        unit = 'yrd'
    return {'value': float(m.group('val')), 'unit': unit}


def _format_duration(seconds: int) -> str:
    if seconds <= 0:
        return '0s'
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    parts: list[str] = []
    if h:
        parts.append(f'{h}h')
    if m:
        parts.append(f'{m}m')
    if s and not h:
        parts.append(f'{s}s')
    elif s and h and not m:
        parts.append(f'{s}s')
    return ''.join(parts) or '0s'


def _parse_target_token(token: str) -> Optional[dict[str, Any]]:
    token = token.strip()
    if not token:
        return None
    if _FREERIDE_RE.match(token):
        return {'type': 'freeride'}
    if _RAMP_RE.match(token):
        return {'type': 'ramp_marker'}

    m = _ZONE_RE.match(token)
    if m:
        z_from = int(m.group('from'))
        z_to = int(m.group('to') or z_from)
        kind = (m.group('kind') or 'power').lower()
        return {
            'type': 'zone',
            'kind': kind,
            'from': z_from,
            'to': z_to,
        }

    m = _PCT_RE.match(token)
    if m:
        a = float(m.group('a'))
        b = float(m.group('b') or a)
        kind = (m.group('kind') or 'power').lower()
        if kind == 'lthr':
            kind = 'hr'
        return {'type': 'percent', 'kind': kind, 'from': a, 'to': b}

    m = _WATTS_RE.match(token)
    if m:
        a = int(m.group('a'))
        b = int(m.group('b') or a)
        return {'type': 'watts', 'from': a, 'to': b}

    m = _BPM_RE.match(token)
    if m:
        a = int(m.group('a'))
        b = int(m.group('b') or a)
        return {'type': 'bpm', 'from': a, 'to': b}

    m = _PACE_ABS_RE.match(token)
    if m:
        return {
            'type': 'pace_abs',
            'from': m.group('a'),
            'to': m.group('b') or m.group('a'),
            'unit': (m.group('unit') or 'km').lower(),
        }

    return None


def _parse_cadence_token(token: str) -> Optional[dict[str, int]]:
    m = _CADENCE_RE.match(token.strip())
    if not m:
        return None
    a = int(m.group('a'))
    b = int(m.group('b') or a)
    return {'from': a, 'to': b}


def _split_step_line(line: str) -> tuple[str, list[str]]:
    """Return (cue, tokens) for a step line starting with '-'."""
    body = line.lstrip()[1:].strip()
    if not body:
        return '', []
    # Timed prompts: "... <!> duration target" — keep text after <!> as tokens.
    if '<!>' in body:
        body = body.split('<!>', 1)[1].strip()
    raw_tokens = body.split()
    # Cue is leading words until first duration/distance/lap/freeride token.
    cue_parts: list[str] = []
    i = 0
    while i < len(raw_tokens):
        tok = raw_tokens[i]
        if (
            _parse_duration_token(tok) is not None
            or _parse_distance_token(tok) is not None
            or tok.lower() in ('lap', 'press')
            or _FREERIDE_RE.match(tok)
        ):
            break
        # "ramp" alone is not duration — but "10m ramp ..." has duration first.
        cue_parts.append(tok)
        i += 1
    return ' '.join(cue_parts).strip(), raw_tokens[i:]


def _parse_step_tokens(tokens: list[str], cue: str = '') -> dict[str, Any]:
    if not tokens:
        raise WorkoutSyntaxError('Пустой шаг тренировки')

    step: dict[str, Any] = {'type': 'step', 'cue': cue or None}
    idx = 0

    if tokens[0].lower() == 'lap' or (
        len(tokens) >= 2 and tokens[0].lower() == 'lap' and tokens[1].lower() == 'press'
    ):
        step['duration'] = {'type': 'lap'}
        idx = 2 if len(tokens) >= 2 and tokens[1].lower() == 'press' else 1
    else:
        dist = _parse_distance_token(tokens[0])
        if dist:
            step['duration'] = {'type': 'distance', **dist}
            idx = 1
        else:
            secs = _parse_duration_token(tokens[0])
            if secs is None:
                raise WorkoutSyntaxError(f'Не удалось разобрать длительность: {tokens[0]}')
            step['duration'] = {'type': 'time', 'seconds': secs}
            idx = 1

    remaining = tokens[idx:]
    is_ramp = False
    targets: list[dict[str, Any]] = []
    cadence = None

    for tok in remaining:
        if _RAMP_RE.match(tok):
            is_ramp = True
            continue
        if _FREERIDE_RE.match(tok):
            targets.append({'type': 'freeride'})
            continue
        cad = _parse_cadence_token(tok)
        if cad:
            cadence = cad
            continue
        target = _parse_target_token(tok)
        if target:
            if target.get('type') == 'ramp_marker':
                is_ramp = True
            else:
                targets.append(target)
            continue
        # "80% HR" and "Z2 pace" are split into two tokens.
        if tok.lower() in ('hr', 'lthr', 'pace', 'power') and targets:
            last = targets[-1]
            if last.get('type') in ('percent', 'zone'):
                kind = tok.lower()
                last['kind'] = 'hr' if kind == 'lthr' else kind
            continue
        # Unknown token — ignore softly for forward-compat (e.g. MMP).
        continue

    if is_ramp:
        step['type'] = 'ramp'
    if targets:
        # For ramp with two percent targets written as "50%-75%", parser may see one token.
        # Also support "50% 75%" as from/to via two percent targets.
        if step['type'] == 'ramp' and len(targets) >= 2 and all(
            t.get('type') == 'percent' for t in targets[:2]
        ):
            step['target'] = {
                'type': 'percent',
                'kind': targets[0].get('kind', 'power'),
                'from': targets[0]['from'],
                'to': targets[1]['to'] if targets[1].get('to') is not None else targets[1]['from'],
            }
        elif len(targets) == 1:
            step['target'] = targets[0]
        else:
            step['target'] = targets[0]
            step['extra_targets'] = targets[1:]
    if cadence:
        step['cadence'] = cadence
    return step


def parse_workout_text(text: str) -> dict[str, Any]:
    """Parse Intervals.icu workout text into a workout_doc AST."""
    if text is None:
        text = ''
    lines = text.replace('\r\n', '\n').replace('\r', '\n').split('\n')

    sections: list[dict[str, Any]] = []
    current: Optional[dict[str, Any]] = None
    pending_repeat: Optional[int] = None

    def ensure_section(name: str = 'Main', repeats: int = 1) -> dict[str, Any]:
        nonlocal current
        if current is None:
            current = {'type': 'section', 'name': name, 'repeats': repeats, 'steps': []}
            sections.append(current)
        return current

    def start_section(name: str, repeats: int = 1) -> None:
        nonlocal current, pending_repeat
        current = {'type': 'section', 'name': name or 'Main', 'repeats': repeats, 'steps': []}
        sections.append(current)
        pending_repeat = None

    for raw in lines:
        line = raw.strip()
        if not line:
            # Intervals.icu: blank line ends a repeat block so later steps
            # (e.g. long Z2 / cooldown) are not multiplied by Nx.
            if current is not None and int(current.get('repeats') or 1) > 1:
                current = None
            pending_repeat = None
            continue

        if line.startswith('-'):
            cue, tokens = _split_step_line(line)
            if pending_repeat and (current is None or current.get('steps')):
                start_section('Intervals', pending_repeat)
            elif pending_repeat and current is not None and not current.get('steps'):
                current['repeats'] = pending_repeat
                pending_repeat = None
            step = _parse_step_tokens(tokens, cue=cue)
            ensure_section()['steps'].append(step)
            continue

        m = _STANDALONE_REPEAT_RE.match(line)
        if m:
            # Starting a new repeat closes the previous repeating section.
            if current is not None and int(current.get('repeats') or 1) > 1:
                current = None
            pending_repeat = int(m.group('count'))
            continue

        m = _REPEAT_HEADER_RE.match(line)
        if m:
            name = (m.group('name') or '').strip() or 'Intervals'
            start_section(name, int(m.group('count')))
            continue

        # Section header (name lives in Workout.name, not in description text)
        start_section(line, 1)

    return {'version': 1, 'sections': sections}


def serialize_workout_doc(doc: dict[str, Any]) -> str:
    """Serialize workout_doc AST back to Intervals-like text."""
    lines: list[str] = []
    if doc.get('title'):
        lines.append(str(doc['title']))
        lines.append('')

    for section in doc.get('sections') or []:
        name = section.get('name') or 'Main'
        repeats = int(section.get('repeats') or 1)
        if repeats > 1:
            lines.append(f'{name} {repeats}x')
        else:
            lines.append(name)
        for step in section.get('steps') or []:
            lines.append(_serialize_step(step))
        lines.append('')

    while lines and lines[-1] == '':
        lines.pop()
    return '\n'.join(lines)


def _serialize_target(target: dict[str, Any]) -> str:
    t = target.get('type')
    if t == 'freeride':
        return 'freeride'
    if t == 'zone':
        z_from = target.get('from', 1)
        z_to = target.get('to', z_from)
        kind = target.get('kind') or 'power'
        base = f'Z{z_from}' if z_from == z_to else f'Z{z_from}-Z{z_to}'
        if kind == 'hr':
            return f'{base} HR'
        if kind == 'pace':
            return f'{base} pace'
        return base
    if t == 'percent':
        a = target.get('from')
        b = target.get('to', a)
        kind = target.get('kind') or 'power'
        pct = f'{_fmt_num(a)}%' if a == b else f'{_fmt_num(a)}-{_fmt_num(b)}%'
        if kind == 'hr':
            return f'{pct} HR'
        if kind == 'pace':
            return f'{pct} pace'
        return pct
    if t == 'watts':
        a = target.get('from')
        b = target.get('to', a)
        return f'{a}w' if a == b else f'{a}-{b}w'
    if t == 'bpm':
        a = target.get('from')
        b = target.get('to', a)
        return f'{a}bpm' if a == b else f'{a}-{b}bpm'
    if t == 'pace_abs':
        a = target.get('from')
        b = target.get('to', a)
        unit = target.get('unit') or 'km'
        pace = a if a == b else f'{a}-{b}'
        return f'{pace}/{unit} pace'
    return ''


def _fmt_num(value: Any) -> str:
    if value is None:
        return '0'
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def _serialize_step(step: dict[str, Any]) -> str:
    parts: list[str] = []
    cue = step.get('cue')
    if cue:
        parts.append(str(cue))

    duration = step.get('duration') or {}
    dtype = duration.get('type')
    if dtype == 'lap':
        parts.append('lap')
        parts.append('press')
    elif dtype == 'distance':
        parts.append(f'{_fmt_num(duration.get("value"))}{duration.get("unit", "mtr")}')
    else:
        parts.append(_format_duration(int(duration.get('seconds') or 0)))

    if step.get('type') == 'ramp':
        parts.append('ramp')

    target = step.get('target')
    if target:
        if step.get('type') == 'ramp' and target.get('type') == 'percent':
            a = target.get('from')
            b = target.get('to', a)
            kind = target.get('kind') or 'power'
            token = f'{_fmt_num(a)}%-{_fmt_num(b)}%'
            if kind == 'hr':
                token += ' HR'
            elif kind == 'pace':
                token += ' pace'
            parts.append(token)
        elif step.get('type') == 'ramp' and target.get('type') == 'watts':
            a = target.get('from')
            b = target.get('to', a)
            parts.append(f'{_fmt_num(a)}-{_fmt_num(b)}w')
        else:
            ser = _serialize_target(target)
            if ser:
                parts.append(ser)

    for extra in step.get('extra_targets') or []:
        ser = _serialize_target(extra)
        if ser:
            parts.append(ser)

    cadence = step.get('cadence')
    if cadence:
        a = cadence.get('from')
        b = cadence.get('to', a)
        parts.append(f'{a}rpm' if a == b else f'{a}-{b}rpm')

    return '- ' + ' '.join(parts)


def _intensity_factor(step: dict[str, Any], ftp: Optional[int]) -> Optional[float]:
    target = step.get('target')
    if not target:
        return None
    t = target.get('type')
    if t == 'freeride':
        return 0.55
    if t == 'percent':
        kind = target.get('kind') or 'power'
        if kind not in ('power',):
            return None
        a = float(target.get('from') or 0)
        b = float(target.get('to') or a)
        return ((a + b) / 2.0) / 100.0
    if t == 'zone':
        kind = target.get('kind') or 'power'
        if kind != 'power':
            return None
        z_from = max(1, min(7, int(target.get('from') or 1)))
        z_to = max(1, min(7, int(target.get('to') or z_from)))
        mids = [_ZONE_MID_PCTS[z - 1] for z in range(z_from, z_to + 1)]
        return (sum(mids) / len(mids)) / 100.0
    if t == 'watts':
        if not ftp or ftp <= 0:
            return None
        a = float(target.get('from') or 0)
        b = float(target.get('to') or a)
        return ((a + b) / 2.0) / float(ftp)
    return None


def _step_duration_seconds(step: dict[str, Any]) -> int:
    duration = step.get('duration') or {}
    if duration.get('type') == 'time':
        return int(duration.get('seconds') or 0)
    return 0


def estimate_metrics(
    doc: dict[str, Any],
    ftp: Optional[int] = None,
) -> dict[str, Any]:
    """Return duration_seconds and planned_load (TSS estimate) for a workout_doc."""
    total_seconds = 0
    load_sum = 0.0
    has_power_load = False

    for section in doc.get('sections') or []:
        repeats = max(1, int(section.get('repeats') or 1))
        section_seconds = 0
        section_load = 0.0
        for step in section.get('steps') or []:
            secs = _step_duration_seconds(step)
            section_seconds += secs
            intensity = _intensity_factor(step, ftp)
            if intensity is not None and secs > 0:
                has_power_load = True
                # TSS ≈ sum(t * IF²) / 36
                section_load += (secs * (intensity ** 2)) / 36.0
        total_seconds += section_seconds * repeats
        load_sum += section_load * repeats

    planned_load: Optional[Decimal]
    if has_power_load:
        planned_load = Decimal(str(round(load_sum, 1)))
    else:
        planned_load = None

    return {
        'duration_seconds': total_seconds,
        'planned_load': planned_load,
    }


def parse_and_estimate(
    text: str,
    ftp: Optional[int] = None,
) -> dict[str, Any]:
    doc = parse_workout_text(text)
    metrics = estimate_metrics(doc, ftp=ftp)
    return {
        'workout_doc': doc,
        'duration_seconds': metrics['duration_seconds'],
        'planned_load': metrics['planned_load'],
    }


@dataclass
class ParsedWorkout:
    workout_doc: dict[str, Any]
    duration_seconds: int
    planned_load: Optional[Decimal]
