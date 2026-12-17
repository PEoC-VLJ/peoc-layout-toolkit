"""SA-012 campaign ledger (decision docs/directives/SA-012_plan_acceptance.md s.5 and s.9).

Every operating-point ATTEMPT is charged BEFORE it runs (failed, aborted and timed-out attempts count). A cache hit is
recorded separately and charges nothing. Caps are hard: charge() raises BudgetExceeded and nothing runs. The ledger file
docs/SA-012/ledger.json is the single record (append-only events)."""
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / 'docs/SA-012/ledger.json'
SCHEMA = 'peoc.sa012.ledger/1'
OP_CATEGORIES = ('smoke_ng10', 'init_AD', 'search', 'em_low', 'fine_primary', 'segmentation')
CAPS = dict(smoke_ng10=3, init_AD=10, search=36, em_low=46, fine_primary=8, segmentation=4, operating_points_total=107,
            drc_lvs_bundles_initial=10, drc_lvs_bundles_finalist=8,
            campaign_wall_s=6 * 3600.0, attempt_wall_s=1800.0, memory_bytes=24e9)


class BudgetExceeded(RuntimeError):
    pass


class Ledger:
    PATH, SCHEMA, CAPS, OPS = PATH, SCHEMA, CAPS, OP_CATEGORIES
    OTHER = ('drc_lvs_bundles_initial', 'drc_lvs_bundles_finalist')
    DECISION = 'docs/directives/SA-012_plan_acceptance.md s.5, s.9'

    def __init__(self, data, path=None):
        self.data, self.path = data, Path(path or self.PATH)

    @classmethod
    def open(cls, path=None):
        p = Path(path or cls.PATH)
        if p.is_file():
            d = json.loads(p.read_text(encoding='utf8'))
        else:
            d = dict(schema=cls.SCHEMA, decision=cls.DECISION, caps=cls.CAPS, totals={k: 0 for k in cls.OPS + cls.OTHER},
                     operating_points_total=0, cache_hits=0, campaign_wall_s=0.0, events=[])
        return cls(d, p)

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=1, default=str) + '\n', encoding='utf8', newline='\n')

    def remaining(self, cat):
        r = self.data['caps'][cat] - self.data['totals'][cat]
        if cat in self.OPS:
            r = min(r, self.data['caps']['operating_points_total'] - self.data['operating_points_total'])
        return r

    def charge(self, cat, n=1, label='', **info):
        if cat not in self.data['totals']:
            raise KeyError(cat)
        if self.remaining(cat) < n:
            raise BudgetExceeded(f'{cat}: {n} requested, {self.remaining(cat)} left ({label})')
        if cat in self.OPS and self.data['campaign_wall_s'] >= self.data['caps']['campaign_wall_s']:
            raise BudgetExceeded(f'campaign wall-time ceiling reached ({label})')
        self.data['totals'][cat] += n
        if cat in self.OPS:
            self.data['operating_points_total'] += n
        self.data['events'].append(dict(t=time.strftime('%Y-%m-%dT%H:%M:%S'), category=cat, n=n, label=label, status='CHARGED', **info))
        self.save()
        return len(self.data['events']) - 1

    def complete(self, idx, **info):
        """Attach the outcome (status, wall_s, peak_rss, iterations, ...) to a charged event; wall time accumulates once."""
        ev = self.data['events'][idx]
        ev.update(info)
        if 'wall_s' in info and ev['category'] in self.OPS and not ev.get('_wall_counted'):
            self.data['campaign_wall_s'] += float(info['wall_s'] or 0.0) / max(1, int(ev.get('shared_by', 1)))
            ev['_wall_counted'] = True
        self.save()

    def hit(self, label, **info):
        self.data['cache_hits'] += 1
        self.data['events'].append(dict(t=time.strftime('%Y-%m-%dT%H:%M:%S'), category='cache_hit', n=0, label=label, **info))
        self.save()

    def close_charge(self):
        self.save()


class CorrectiveLedger(Ledger):
    """Separate ledger of the corrective campaign (docs/directives/SA-012_pilot_assessment.md s.7). The original pilot
    ledger (docs/SA-012/ledger.json) is closed at 74/107 and never rewritten."""
    PATH = ROOT / 'docs/SA-012/corrective/ledger.json'
    SCHEMA = 'peoc.sa012.corrective_ledger/1'
    OPS = ('coarse_primary', 'fine_primary', 'fine_low', 'segmentation', 'gui_electrical')
    OTHER = ('psp_reference', 'drc_lvs_bundles')
    CAPS = dict(coarse_primary=4, fine_primary=4, fine_low=4, segmentation=2, gui_electrical=2, operating_points_total=16,
                psp_reference=4, drc_lvs_bundles=6, campaign_wall_s=2 * 3600.0, attempt_wall_s=1800.0,
                min_available_memory_bytes=2e9, min_free_disk_bytes=3e9)
    DECISION = 'docs/directives/SA-012_pilot_assessment.md s.7'
