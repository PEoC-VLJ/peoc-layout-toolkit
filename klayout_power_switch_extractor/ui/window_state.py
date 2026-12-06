"""rc6 GUI-06: versioned extractor-window geometry for KLayout's configuration (pure Python, no pya).

Stored value (JSON text under CONFIG_KEY): {"schema": SCHEMA, "x", "y", "width", "height": int (NORMAL geometry, never a
minimised one), "maximised": bool}. Restoration validates schema, types, bounds and screen accessibility; anything else
gives None and the caller uses its default placement.
"""
import json

CONFIG_KEY = 'peoc-extractor-window'
SCHEMA = 'peoc.extractor_window/1'
COORD_LIMIT = 100_000                 # |x|, |y| in logical pixels
MIN_W, MIN_H = 320, 240
MAX_W, MAX_H = 20_000, 20_000
TITLE_H = 30                          # the title bar strip must be reachable
MIN_VISIBLE_W = 100


def _int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def encode(x, y, width, height, maximised):
    """JSON text, or None if the geometry itself is not storable (e.g. a degenerate rectangle)."""
    rec = dict(schema=SCHEMA, x=x, y=y, width=width, height=height, maximised=bool(maximised))
    ok, _ = validate(rec)
    return json.dumps(rec, sort_keys=True) if ok else None


def validate(rec):
    """(True, None) or (False, reason)."""
    if not isinstance(rec, dict):
        return False, 'not an object'
    if rec.get('schema') != SCHEMA:
        return False, f"unknown schema {str(rec.get('schema'))[:40]!r}"
    for k in ('x', 'y', 'width', 'height'):
        if not _int(rec.get(k)):
            return False, f'{k} is not an integer'
    if not isinstance(rec.get('maximised'), bool):
        return False, 'maximised is not a boolean'
    if abs(rec['x']) > COORD_LIMIT or abs(rec['y']) > COORD_LIMIT:
        return False, 'position out of bounds'
    if not (MIN_W <= rec['width'] <= MAX_W and MIN_H <= rec['height'] <= MAX_H):
        return False, 'size out of bounds'
    return True, None


def _intersection(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[0] + a[2], b[0] + b[2]), min(a[1] + a[3], b[1] + b[3])
    return max(0, x1 - x0), max(0, y1 - y0)


def place(text, screens):
    """text: stored JSON (or None/''); screens: list of available areas (x, y, w, h).
    Returns (dict(x, y, width, height, maximised), None) or (None, reason) -> use the default placement."""
    if not text:
        return None, 'no stored geometry'
    try:
        rec = json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return None, 'stored geometry is not valid JSON'
    ok, why = validate(rec)
    if not ok:
        return None, f'stored geometry refused: {why}'
    scr = [tuple(int(v) for v in s) for s in (screens or []) if len(s) == 4 and s[2] > 0 and s[3] > 0]
    if not scr:
        return None, 'no screen information'
    x, y, w, h = rec['x'], rec['y'], rec['width'], rec['height']
    title = (x, y, w, TITLE_H)
    best, best_area = None, 0
    for s in scr:
        iw, ih = _intersection(title, s)
        if iw >= min(MIN_VISIBLE_W, w) and ih >= TITLE_H // 2 and iw * ih > best_area:
            best, best_area = s, iw * ih
    if best is None:
        return None, 'stored position is not on an available screen (monitor removed or rearranged)'
    sx, sy, sw, sh = best
    w, h = min(w, sw), min(h, sh)                            # never larger than the screen that holds the title bar
    x = min(max(x, sx), sx + sw - w)
    y = min(max(y, sy), sy + sh - h)
    return dict(x=x, y=y, width=w, height=h, maximised=rec['maximised']), None
