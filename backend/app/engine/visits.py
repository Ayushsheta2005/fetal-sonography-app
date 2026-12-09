"""Serial visits: turn archived reports into compact per-visit values and
group them into one pregnancy, so charts and the trend table can show
earlier visits of the same pregnancy."""
import re
from datetime import date, datetime, timedelta
from typing import Optional

PREGNANCY_EDD_WINDOW_DAYS = 28   # EDDs this close belong to the same pregnancy


def parse_date(s) -> Optional[date]:
    """dd/mm/yyyy, dd-mm-yyyy or ISO (yyyy-mm-dd...) -> date."""
    if not s:
        return None
    s = str(s).strip()
    m = re.match(r'^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})', s)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', s)
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    return None


def _num(v) -> Optional[float]:
    m = re.search(r'-?\d+(?:\.\d+)?', str(v)) if v not in (None, '', '—') else None
    return float(m.group(0)) if m else None


def compact_visit(rd: dict, created_at: Optional[str] = None, report_id=None) -> dict:
    """Pull the numbers we chart / tabulate out of an archived report_data."""
    rd = rd or {}
    v = {'report_id': report_id, 'created_at': created_at,
         'exam_date': rd.get('exam_date') or '', 'ga_days': _num(rd.get('ga_days')),
         'edd': rd.get('edd_scan') or rd.get('edd_lmp') or ''}
    for row in rd.get('biometry') or []:
        if not isinstance(row, dict) or 'mean' in str(row.get('meas', '')).lower():
            continue   # expected means were never measured
        key = str(row.get('param', '')).lower().split(' ')[0]
        if key in ('bpd', 'hc', 'ac', 'fl', 'efw', 'crl'):
            v[key] = _num(row.get('meas'))
            p = _num(row.get('perc'))
            if p is not None:
                v[f'{key}_p'] = p
    dop = rd.get('doppler') or {}
    v['uta_pi'] = _num(dop.get('mean'))
    for k in ('uma_pi', 'mca_pi', 'cpr', 'dv_piv'):
        v[k] = _num(dop.get(k))
    return {k: val for k, val in v.items() if val not in (None, '')}


def visit_day(v: dict) -> Optional[date]:
    return parse_date(v.get('exam_date')) or parse_date(v.get('created_at'))


def same_pregnancy(visits: list, edd) -> list:
    """Visits whose EDD is within the window of `edd`; visits without an EDD
    are matched by implied conception date when possible. One visit per exam
    day (the most recently saved wins). Sorted oldest first."""
    target = parse_date(edd)
    picked = []
    for v in visits:
        ve = parse_date(v.get('edd'))
        if target and ve:
            if abs((ve - target).days) > PREGNANCY_EDD_WINDOW_DAYS:
                continue
        elif target and v.get('ga_days') and visit_day(v):
            implied = visit_day(v) + timedelta(days=280 - v['ga_days'])
            if abs((implied - target).days) > PREGNANCY_EDD_WINDOW_DAYS:
                continue
        picked.append(v)
    by_day = {}
    for v in sorted(picked, key=lambda x: str(x.get('created_at') or '')):
        by_day[visit_day(v) or v.get('created_at')] = v     # later save replaces earlier same-day one
    return sorted(by_day.values(), key=lambda x: (visit_day(x) or date.min, str(x.get('created_at') or '')))


def quartile(p: Optional[float]) -> Optional[int]:
    return None if p is None else min(3, int(p // 25))
