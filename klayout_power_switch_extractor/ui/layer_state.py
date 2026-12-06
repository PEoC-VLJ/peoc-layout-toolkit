"""rc6 GUI-01: restorable layer-property state of ONE layer list of ONE layout view (pure Python, no pya).

The Field analysis "analysis view" hides the layout fill. Before it changes anything it takes a snapshot of the entries it
may touch; release restores exactly those entries. Rules (fail safe, never guess):
* An entry is identified by a key given by the caller (KLayout: the layer-properties node id; fallback: source + name).
  Keys that occur more than once in the snapshot or in the current list are AMBIGUOUS: never modified, reported.
* Only entries this module changed are restored, and only if they still hold the values it applied. An entry the user
  changed in the meantime is left as it is and reported (MODIFIED). Entries added later are never touched.
* Entries that disappeared are reported (UNMATCHED). Failures of the caller's setter are reported (FAILED).
* After a restore the state is spent: a second release is a no-op.
"""
from collections import Counter

PROPS = ('visible', 'dither_pattern', 'width', 'transparent')


def _props(p):
    return {k: p.get(k) for k in PROPS}


class LayerState:
    def __init__(self, view_token, list_index, entries):
        """entries: iterable of (key, props) in list order, props a dict with PROPS."""
        entries = list(entries)
        counts = Counter(k for k, _ in entries)
        self.view_token = view_token
        self.list_index = list_index
        self.ambiguous = sorted({k for k, n in counts.items() if n > 1}, key=repr)
        self.original = {k: _props(p) for k, p in entries if counts[k] == 1}
        self.applied = {}
        self.spent = False

    def can_modify(self, key):
        return not self.spent and key in self.original

    def note_applied(self, key, props):
        """Record what the caller set on `key` (only allowed for keys of the snapshot that are unambiguous)."""
        if not self.can_modify(key):
            raise KeyError(f'layer entry {key!r} is not restorable (ambiguous, new or state spent)')
        self.applied[key] = _props(props)

    def plan_apply(self, current_entries, desired):
        """desired: dict key -> props wanted for the analysis view. Returns (changes, skipped): changes only for keys that
        are unique now and in the snapshot; everything else is skipped and named."""
        counts = Counter(k for k, _ in current_entries)
        changes, skipped = [], []
        for key, props in desired.items():
            if counts.get(key, 0) == 1 and self.can_modify(key):
                changes.append((key, _props(props)))
            else:
                skipped.append(key)
        return changes, skipped

    def plan_restore(self, current_entries):
        """Returns (changes, report). changes: list of (key, original props) to set. report: dict of lists."""
        report = dict(restored=[], unmatched=[], ambiguous=list(self.ambiguous), modified=[], failed=[])
        if self.spent:
            return [], report
        cur = {}
        counts = Counter()
        for k, p in current_entries:
            counts[k] += 1
            cur[k] = _props(p)
        changes = []
        for key, applied in self.applied.items():
            if counts.get(key, 0) == 0:
                report['unmatched'].append(key)
            elif counts[key] > 1:
                report['ambiguous'].append(key)
            elif cur[key] != applied:
                report['modified'].append(key)
            elif cur[key] != self.original[key]:
                changes.append((key, self.original[key]))
            else:
                report['restored'].append(key)       # nothing to do: already equal to the original
        return changes, report

    def finish(self, report, done, failed):
        """Record the outcome of applying plan_restore's changes and spend the state."""
        report['restored'] += list(done)
        report['failed'] += list(failed)
        self.spent = True
        self.applied = {}
        return report


def report_text(report, view_label='view'):
    """Human-readable note for the Details panel; None when everything was restored cleanly."""
    parts = []
    for name, text in (('unmatched', 'no longer in the layer list'), ('ambiguous', 'ambiguous (duplicate entries), not changed'),
                       ('modified', 'changed by the user meanwhile, left as is'), ('failed', 'could not be restored')):
        if report.get(name):
            parts.append(f"{len(report[name])} {text}")
    if not parts:
        return None
    return f"Layer display of the {view_label}: {len(report.get('restored', []))} entries restored; " + '; '.join(parts) + '.'
