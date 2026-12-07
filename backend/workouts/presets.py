"""Built-in workout presets suggested from a workout title.

Recognizes:
- classic intervals ``5x5``, ``6×3``, ``4 x 8`` (minutes)
- anaerobic shorts ``10x30s``, ``8x40/20``
- steady / endurance / Zone 2 titles
- intensity keywords (VO2, sweet spot, threshold, anaerobic, tempo)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional

from workouts.intervals_syntax import parse_and_estimate


# repeats × work_minutes, optional shorter recovery
_NXM_REST_RE = re.compile(
    r'(?<!\d)(?P<reps>[2-9]|1\d|20)\s*[x×хX]\s*(?P<work>\d{1,2})'
    r'(?:\s*(?:/|r|rest|отдых)\s*(?P<rest>\d{1,2}))?(?!\d)',
    re.IGNORECASE,
)

# anaerobic with explicit seconds: 10x30s, 8x40s/20, 12x30s/30s
_NXSEC_RE = re.compile(
    r'(?<!\d)(?P<reps>[2-9]|1\d|2\d|30)\s*[x×хX]\s*'
    r'(?P<work>\d{1,3})\s*s'
    r'(?:\s*/\s*(?P<rest>\d{1,3})\s*s?)?',
    re.IGNORECASE,
)

# tabata-style without unit when work looks like seconds: 8x40/20, 12x30/30
_NXSEC_SLASH_RE = re.compile(
    r'(?<!\d)(?P<reps>[2-9]|1\d|2\d|30)\s*[x×хX]\s*'
    r'(?P<work>\d{1,3})\s*/\s*(?P<rest>\d{1,3})(?:\s*s)?(?!\d)',
    re.IGNORECASE,
)

# steady duration: 90m, 1h30m, 2h, 90
_STEADY_DURATION_RE = re.compile(
    r'(?:'
    r'(?:(?P<h>\d+)\s*h(?:ours?)?)?(?:(?P<m>\d+)\s*m(?:in(?:utes?)?)?)?'
    r'|(?P<mins_only>\d{2,3})\s*(?:min|м|мин)?'
    r')',
    re.IGNORECASE,
)


@dataclass(frozen=True)
class IntervalRecipe:
    key: str
    title: str
    summary: str
    kind: str  # 'intervals' | 'steady'
    reps: int
    work_seconds: int
    rest_seconds: int
    work_pct: int
    rest_pct: int = 50
    warmup_minutes: int = 10
    cooldown_minutes: int = 10


def work_pct_for_seconds(work_seconds: int) -> int:
    """Pick a sensible %FTP target from interval length."""
    if work_seconds <= 45:
        return 150  # anaerobic / neuromuscular
    if work_seconds <= 120:
        return 120
    if work_seconds <= 240:
        return 110
    if work_seconds <= 360:
        return 100
    if work_seconds <= 600:
        return 95
    if work_seconds <= 1200:
        return 88
    return 75


def _named_overrides(title: str) -> Optional[dict[str, Any]]:
    """Keyword tweaks for intensity / naming."""
    lower = title.casefold()
    if any(k in lower for k in (
        'anaerobic', 'анаэроб', 'нм', 'nm', 'neuromuscular', 'нейро',
    )):
        return {'work_pct': 150, 'rest_pct': 40, 'label': 'Анаэроб'}
    if any(k in lower for k in ('vo2', 'во2', 'емкость')):
        return {'work_pct': 110, 'label': 'VO2'}
    if any(k in lower for k in ('sweet', 'ss', 'свит', 'sweetspot')):
        return {'work_pct': 88, 'label': 'Sweet Spot'}
    if any(k in lower for k in ('threshold', 'порог')) and 'ftp' not in lower:
        return {'work_pct': 95, 'label': 'Threshold'}
    if re.search(r'\bftp\b', lower) or 'sst' in lower:
        return {'work_pct': 95, 'label': 'Threshold'}
    if any(k in lower for k in ('tempo', 'темпо')):
        return {'work_pct': 80, 'label': 'Tempo'}
    if any(k in lower for k in (
        'zone 2', 'zone2', 'z2', 'зона 2', 'зона2',
        'endurance', 'выносливость', 'аэроб',
    )):
        return {'work_pct': 65, 'label': 'Zone 2'}
    return None


def _parse_steady_duration_minutes(text: str, default: int = 90) -> int:
    # Prefer explicit duration tokens near the end / anywhere.
    candidates = list(_STEADY_DURATION_RE.finditer(text))
    for match in reversed(candidates):
        h = int(match.group('h') or 0)
        m = int(match.group('m') or 0)
        mins_only = match.group('mins_only')
        if mins_only and not h and not m:
            value = int(mins_only)
            if 20 <= value <= 360:
                return value
        if h or m:
            total = h * 60 + m
            if 20 <= total <= 360:
                return total
    return default


def _match_steady_title(title: str) -> Optional[IntervalRecipe]:
    lower = title.casefold()
    steady_keys = (
        'zone 2', 'zone2', 'z2', 'зона 2', 'зона2',
        'endurance', 'выносливость', 'аэробн',
        'easy', 'легк', 'восстанов', 'recovery',
    )
    if not any(k in lower for k in steady_keys):
        return None

    # Don't treat "5x5 zone 2" as pure steady if NxM present — intervals win elsewhere.
    if _NXM_REST_RE.search(title) or _NXSEC_RE.search(title):
        return None

    minutes = _parse_steady_duration_minutes(title, default=90)
    if any(k in lower for k in ('восстанов', 'easy', 'легк', 'recovery')):
        work_pct = 55
        label = 'Recovery'
        key = f'recovery-{minutes}m'
        pretty = f'Recovery {minutes} мин'
    else:
        work_pct = 65
        label = 'Zone 2'
        key = f'z2-{minutes}m'
        pretty = f'Zone 2 · {minutes} мин'

    summary = (
        f'Разминка 10 мин, основной блок {minutes} мин на ~{work_pct}% FTP ({label}), '
        f'заминка 10 мин'
    )
    return IntervalRecipe(
        key=key,
        title=pretty,
        summary=summary,
        kind='steady',
        reps=1,
        work_seconds=minutes * 60,
        rest_seconds=0,
        work_pct=work_pct,
        rest_pct=50,
        warmup_minutes=10,
        cooldown_minutes=10,
    )


def parse_interval_title(title: str) -> Optional[IntervalRecipe]:
    text = (title or '').strip()
    if not text:
        return None

    # Anaerobic / short seconds first
    sec_match = _NXSEC_RE.search(text)
    slash_match = None if sec_match else _NXSEC_SLASH_RE.search(text)
    if slash_match:
        # Avoid stealing minute patterns like 5x5/2 — require work looking like seconds.
        work_guess = int(slash_match.group('work'))
        if work_guess < 15:
            slash_match = None
    active_sec = sec_match or slash_match
    if active_sec:
        reps = int(active_sec.group('reps'))
        work = int(active_sec.group('work'))
        rest_raw = active_sec.group('rest')
        rest = int(rest_raw) if rest_raw else work
        if reps < 2 or reps > 40 or work < 10 or work > 180 or rest < 5 or rest > 300:
            return None
        override = _named_overrides(text)
        work_pct = override['work_pct'] if override else work_pct_for_seconds(work)
        rest_pct = int(override.get('rest_pct', 40)) if override else 40
        label = override['label'] if override else 'Анаэроб'
        key = f'{reps}x{work}s' + (f'r{rest}' if rest != work else '')
        pretty = f'{reps}×{work}с'
        if rest != work:
            pretty += f' / {rest}с'
        pretty = f'{pretty} ({label})'
        summary = (
            f'Разминка 10 мин, затем {reps}×{work} с на ~{work_pct}% FTP '
            f'с отдыхом {rest} с (~{rest_pct}% FTP), заминка 10 мин'
        )
        return IntervalRecipe(
            key=key,
            title=pretty,
            summary=summary,
            kind='intervals',
            reps=reps,
            work_seconds=work,
            rest_seconds=rest,
            work_pct=work_pct,
            rest_pct=rest_pct,
        )

    match = _NXM_REST_RE.search(text)
    if match:
        reps = int(match.group('reps'))
        work = int(match.group('work'))
        if reps < 2 or reps > 20 or work < 1 or work > 60:
            return None
        rest_raw = match.groupdict().get('rest')
        rest = int(rest_raw) if rest_raw else work
        if rest < 1 or rest > 60:
            rest = work

        override = _named_overrides(text)
        work_seconds = work * 60
        work_pct = override['work_pct'] if override else work_pct_for_seconds(work_seconds)
        rest_pct = int(override['rest_pct']) if override and 'rest_pct' in override else 50
        label = override['label'] if override else None

        key = f'{reps}x{work}' + (f'r{rest}' if rest != work else '')
        pretty = f'{reps}×{work}'
        if rest != work:
            pretty += f' / {rest}'
        if label:
            pretty = f'{pretty} ({label})'

        summary = (
            f'Разминка 10 мин, затем {reps}×{work} мин '
            f'на ~{work_pct}% FTP с отдыхом {rest} мин (~{rest_pct}% FTP), заминка 10 мин'
        )
        return IntervalRecipe(
            key=key,
            title=pretty,
            summary=summary,
            kind='intervals',
            reps=reps,
            work_seconds=work_seconds,
            rest_seconds=rest * 60,
            work_pct=work_pct,
            rest_pct=rest_pct,
        )

    return _match_steady_title(text)


def _format_duration_token(seconds: int) -> str:
    if seconds >= 60 and seconds % 60 == 0:
        return f'{seconds // 60}m'
    if seconds >= 60:
        m, s = divmod(seconds, 60)
        return f'{m}m{s}s' if s else f'{m}m'
    return f'{seconds}s'


def _intensity_token(pct: float, ftp: Optional[int] = None) -> str:
    """Prefer absolute watts when FTP is known so the workout matches the athlete."""
    if ftp and ftp > 0:
        return f'{int(round(ftp * float(pct) / 100.0))}w'
    value = int(pct) if float(pct) == int(pct) else pct
    return f'{value}%'


def _ramp_token(pct_from: float, pct_to: float, ftp: Optional[int] = None) -> str:
    if ftp and ftp > 0:
        a = int(round(ftp * float(pct_from) / 100.0))
        b = int(round(ftp * float(pct_to) / 100.0))
        return f'{a}-{b}w'
    a = int(pct_from) if float(pct_from) == int(pct_from) else pct_from
    b = int(pct_to) if float(pct_to) == int(pct_to) else pct_to
    return f'{a}%-{b}%'


def build_description(recipe: IntervalRecipe, ftp: Optional[int] = None) -> str:
    wu = recipe.warmup_minutes
    cd = recipe.cooldown_minutes
    if recipe.kind == 'steady':
        work_tok = _format_duration_token(recipe.work_seconds)
        lines = [
            'Warmup',
            f'- {wu}m ramp {_ramp_token(50, 65, ftp)}',
            '',
            'Endurance',
            f'- {work_tok} {_intensity_token(recipe.work_pct, ftp)}',
            '',
            'Cooldown',
            f'- {cd}m ramp {_ramp_token(60, 40, ftp)}',
            '',
        ]
        return '\n'.join(lines)

    work_tok = _format_duration_token(recipe.work_seconds)
    rest_tok = _format_duration_token(recipe.rest_seconds)
    lines = [
        'Warmup',
        f'- {wu}m ramp {_ramp_token(50, 75, ftp)}',
        '',
        f'Main Set {recipe.reps}x',
        f'- {work_tok} {_intensity_token(recipe.work_pct, ftp)}',
        f'- {rest_tok} {_intensity_token(recipe.rest_pct, ftp)}',
        '',
        'Cooldown',
        f'- {cd}m ramp {_ramp_token(60, 40, ftp)}',
        '',
    ]
    return '\n'.join(lines)


# Catalog of showcase examples (for UI autocomplete / docs)
CATALOG_EXAMPLES: tuple[dict[str, str], ...] = (
    # Zone 2 / endurance
    {
        'example': 'Zone 2 90m',
        'title': 'Zone 2 · 90 мин',
        'blurb': 'Аэробная выносливость: ~65% FTP, спокойный длинный блок',
    },
    {
        'example': 'Zone 2 2h',
        'title': 'Zone 2 · 2ч',
        'blurb': 'Длинная зона 2 на выносливость (~65% FTP)',
    },
    {
        'example': 'Z2 60m',
        'title': 'Z2 · 60 мин',
        'blurb': 'Часовая аэробная тренировка в зоне 2',
    },
    {
        'example': 'Endurance 90',
        'title': 'Endurance · 90 мин',
        'blurb': 'Базовая выносливость (Zone 2)',
    },
    {
        'example': 'Recovery 45m',
        'title': 'Recovery · 45 мин',
        'blurb': 'Восстановительная поездка (~55% FTP)',
    },
    # Classic / threshold / VO2
    {
        'example': '5x5',
        'title': '5×5',
        'blurb': 'Классика: 5 интервалов по 5 мин с отдыхом 5 мин (~100% FTP)',
    },
    {
        'example': '4x4',
        'title': '4×4',
        'blurb': '4×4 мин на ~110% FTP с отдыхом 4 мин',
    },
    {
        'example': '6x3',
        'title': '6×3',
        'blurb': 'Короткие VO2-интервалы: 6×3 мин с отдыхом 3 мин (~110% FTP)',
    },
    {
        'example': '8x2',
        'title': '8×2',
        'blurb': 'Короткие повторы: 8×2 мин (~120% FTP)',
    },
    {
        'example': '5x4',
        'title': '5×4',
        'blurb': '5×4 мин на ~110% FTP',
    },
    {
        'example': '4x8',
        'title': '4×8',
        'blurb': 'Пороговые: 4×8 мин с отдыхом 8 мин (~95% FTP)',
    },
    {
        'example': '3x10',
        'title': '3×10',
        'blurb': '3×10 мин на ~95% FTP',
    },
    {
        'example': '3x12 sweet spot',
        'title': '3×12 Sweet Spot',
        'blurb': 'Длинные интервалы на ~88% FTP',
    },
    {
        'example': '2x20',
        'title': '2×20',
        'blurb': 'Классика порога: 2×20 мин (~88% FTP)',
    },
    {
        'example': '4x8 VO2',
        'title': '4×8 VO2',
        'blurb': 'Длинные VO2-интервалы (~110% FTP)',
    },
    # Anaerobic
    {
        'example': '10x30s',
        'title': '10×30с (Анаэроб)',
        'blurb': 'Анаэробные ускорения: 10×30 с на ~150% FTP, отдых 30 с',
    },
    {
        'example': '8x40/20',
        'title': '8×40/20с (Анаэроб)',
        'blurb': 'Короткие жёсткие: 40 с работа / 20 с отдых',
    },
    {
        'example': '12x30/30 anaerobic',
        'title': '12×30/30с (Анаэроб)',
        'blurb': 'Серия 30/30 на высокой мощности',
    },
    {
        'example': '6x1m anaerobic',
        'title': '6×1 мин (Анаэроб)',
        'blurb': 'Минутные анаэробные интервалы (~150% FTP)',
    },
    {
        'example': '5x2 anaerobic',
        'title': '5×2 (Анаэроб)',
        'blurb': '5×2 мин анаэробной работы с полным восстановлением',
    },
)


def suggest_from_title(title: str, ftp: Optional[int] = None) -> Optional[dict[str, Any]]:
    recipe = parse_interval_title(title)
    if recipe is None:
        return None
    description = build_description(recipe, ftp=ftp)
    metrics = parse_and_estimate(description, ftp=ftp)
    load = metrics['planned_load']
    return {
        'matched': True,
        'key': recipe.key,
        'title': recipe.title,
        'summary': recipe.summary,
        'description': description,
        'workout_doc': metrics['workout_doc'],
        'duration_seconds': metrics['duration_seconds'],
        'planned_load': float(load) if load is not None else None,
        'params': {
            'kind': recipe.kind,
            'reps': recipe.reps,
            'work_seconds': recipe.work_seconds,
            'rest_seconds': recipe.rest_seconds,
            'work_pct': recipe.work_pct,
            'rest_pct': recipe.rest_pct,
        },
    }


def catalog_payload() -> dict[str, Any]:
    return {
        'hint': (
            'Введите название вроде Zone 2, 5×5 или 10×30s — '
            'предложим готовую структуру: разминка, основная часть и заминка'
        ),
        'examples': list(CATALOG_EXAMPLES),
    }
