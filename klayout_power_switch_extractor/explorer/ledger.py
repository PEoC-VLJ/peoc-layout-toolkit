"""Resource ledger with the hard Checkpoint 2 caps (decision of 2026-12-07, s.9).

Every expensive action is charged BEFORE it runs; a charge that would exceed a cap raises BudgetExceeded and nothing is
run. Failed and aborted attempts stay charged. The ledger is persisted as JSON after every charge so that separate runs
accumulate. Additional RSS is measured against the RSS at ledger creation of the current process.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import time
from pathlib import Path

GIB = 2 ** 30

CAPS = dict(
    exhaustive_candidates_max=16,
    exhaustive_candidates_min=8,
    exhaustive_pairs_per_fixture_mesh=120,
    map_candidates=64,
    map_queries=63,
    role_restricted_queries=256,
    unique_contact_nodes_per_run=5000,
    mesh_nodes_per_assembly=2_000_000,
    common_mesh_assemblies=24,
    direct_pair_factorisations=600,
    partition_configurations_per_mesh=8,
    reduced_pair_factorisations=1000,
    contact_response_rhs=25_000,
    production_manual_per_fixture=8,
    production_manual_total=40,
    refined_monolithic_references=3,
    independent_fvm_cases=3,
    mesh_levels_per_fixture=3,
    preflight_memory_bytes=6 * GIB,
    rss_additional_bytes=8 * GIB,
    fixture_run_seconds=30 * 60,
    total_compute_seconds=4 * 3600,
)

COUNTERS = ('common_mesh_assemblies', 'direct_pair_factorisations', 'reduced_pair_factorisations',
            'contact_response_rhs', 'production_manual_total', 'refined_monolithic_references',
            'independent_fvm_cases', 'map_queries', 'role_restricted_queries', 'total_compute_seconds')


class BudgetExceeded(RuntimeError):
    pass


def rss_bytes():
    try:
        import psutil
        return int(psutil.Process(os.getpid()).memory_info().rss)
    except Exception:                       # pragma: no cover
        return 0


@dataclass
class Run:
    ledger: 'Ledger'
    fixture: str
    t0: float

    def check_time(self):
        el = time.perf_counter() - self.t0
        if el > CAPS['fixture_run_seconds']:
            raise BudgetExceeded(f'fixture run {self.fixture} exceeded {CAPS["fixture_run_seconds"]} s')
        self.ledger.check_rss()


class Ledger:
    """path=None: in-memory (unit tests on synthetic fixtures, never charged to the CP2 campaign)."""

    def __init__(self, path=None, caps=None, schema='peoc.sa011.cp2_ledger/1', counters=COUNTERS):
        self.path = Path(path) if path else None
        self.caps = dict(CAPS, **(caps or {}))
        self.rss0 = rss_bytes()
        self.peak_additional_rss = 0
        if self.path and self.path.is_file():
            self.data = json.loads(self.path.read_text(encoding='utf8'))
        else:
            self.data = dict(schema=schema, caps=self.caps, totals={k: 0 for k in counters},
                             per_fixture={}, per_mesh={}, events=[])
        self.data['caps'] = self.caps

    # ---------------------------------------------------------------------------------------------- persistence
    def save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix('.partial')
            tmp.write_text(json.dumps(self.data, indent=1, sort_keys=True) + '\n', encoding='utf8', newline='\n')
            tmp.replace(self.path)

    def event(self, kind, **kw):
        self.data['events'].append(dict(kind=kind, t=time.strftime('%Y-%m-%dT%H:%M:%S'), **kw))
        self.save()

    # ---------------------------------------------------------------------------------------------- checks
    def check_rss(self):
        add = max(0, rss_bytes() - self.rss0)
        self.peak_additional_rss = max(self.peak_additional_rss, add)
        if add > self.caps['rss_additional_bytes']:
            self.event('ABORT_RSS', additional_rss=add)
            raise BudgetExceeded(f'additional RSS {add / GIB:.2f} GiB > {self.caps["rss_additional_bytes"] / GIB:.0f} GiB')
        return add

    def preflight(self, estimate_bytes, what):
        ok = estimate_bytes <= self.caps['preflight_memory_bytes']
        self.event('PREFLIGHT', what=what, estimate_bytes=int(estimate_bytes), ok=ok)
        if not ok:
            raise BudgetExceeded(f'{what}: preflight memory estimate {estimate_bytes / GIB:.2f} GiB > '
                                 f'{self.caps["preflight_memory_bytes"] / GIB:.0f} GiB')

    def charge(self, counter, n=1, *, fixture=None, mesh=None, note=''):
        tot = self.data['totals']
        cap = self.caps[counter]
        if tot.get(counter, 0) + n > cap:
            self.event('REFUSED', counter=counter, n=n, fixture=fixture, note=note)
            raise BudgetExceeded(f'{counter}: {tot.get(counter, 0)} + {n} > cap {cap}')
        if fixture is not None and counter == 'production_manual_total':
            pf = self.data['per_fixture'].setdefault(fixture, {})
            if pf.get('production_manual', 0) + n > self.caps['production_manual_per_fixture']:
                self.event('REFUSED', counter='production_manual_per_fixture', n=n, fixture=fixture)
                raise BudgetExceeded(f'production manual comparisons for {fixture} exceed the per-fixture cap')
            pf['production_manual'] = pf.get('production_manual', 0) + n
        tot[counter] = tot.get(counter, 0) + n
        self.event('CHARGE', counter=counter, n=n, fixture=fixture, mesh=mesh, note=note)

    def register_mesh(self, fixture, mesh_key, nodes):
        if nodes > self.caps['mesh_nodes_per_assembly']:
            self.event('REFUSED', counter='mesh_nodes_per_assembly', n=nodes, fixture=fixture)
            raise BudgetExceeded(f'{nodes} mesh nodes > {self.caps["mesh_nodes_per_assembly"]}')
        pf = self.data['per_fixture'].setdefault(fixture, {})
        levels = set(pf.get('mesh_levels', []))
        levels.add(mesh_key)
        if len(levels) > self.caps['mesh_levels_per_fixture']:
            self.event('REFUSED', counter='mesh_levels_per_fixture', fixture=fixture, mesh=mesh_key)
            raise BudgetExceeded(f'{fixture}: more than {self.caps["mesh_levels_per_fixture"]} mesh levels')
        pf['mesh_levels'] = sorted(levels)
        self.save()

    def charge_partition_configuration(self, mesh_id):
        pm = self.data['per_mesh'].setdefault(mesh_id, {})
        if pm.get('partition_configurations', 0) + 1 > self.caps['partition_configurations_per_mesh']:
            self.event('REFUSED', counter='partition_configurations_per_mesh', mesh=mesh_id)
            raise BudgetExceeded(f'more than {self.caps["partition_configurations_per_mesh"]} partition configurations on {mesh_id}')
        pm['partition_configurations'] = pm.get('partition_configurations', 0) + 1
        self.event('CHARGE', counter='partition_configurations_per_mesh', mesh=mesh_id)

    def check_pairs(self, n_candidates, n_pairs, kind):
        if kind == 'exhaustive':
            if not (self.caps['exhaustive_candidates_min'] <= n_candidates <= self.caps['exhaustive_candidates_max']):
                raise BudgetExceeded(f'exhaustive pilot needs {self.caps["exhaustive_candidates_min"]}-'
                                     f'{self.caps["exhaustive_candidates_max"]} candidates, got {n_candidates}')
            if n_pairs > self.caps['exhaustive_pairs_per_fixture_mesh']:
                raise BudgetExceeded(f'{n_pairs} pairs > {self.caps["exhaustive_pairs_per_fixture_mesh"]}')
        elif kind == 'map':
            if n_candidates > self.caps['map_candidates']:
                raise BudgetExceeded(f'map with {n_candidates} candidates > {self.caps["map_candidates"]}')

    def check_contact_nodes(self, n):
        if n > self.caps['unique_contact_nodes_per_run']:
            self.event('REFUSED', counter='unique_contact_nodes_per_run', n=n)
            raise BudgetExceeded(f'{n} unique contact nodes > {self.caps["unique_contact_nodes_per_run"]}')

    # ---------------------------------------------------------------------------------------------- runs
    def start(self, fixture):
        if self.data['totals']['total_compute_seconds'] >= self.caps['total_compute_seconds']:
            raise BudgetExceeded('total compute budget of this ledger used')
        self.event('RUN_START', fixture=fixture)
        return Run(self, fixture, time.perf_counter())

    def finish(self, run, status='OK', **kw):
        el = time.perf_counter() - run.t0
        self.data['totals']['total_compute_seconds'] = self.data['totals'].get('total_compute_seconds', 0) + el
        pf = self.data['per_fixture'].setdefault(run.fixture, {})
        pf['wall_s'] = pf.get('wall_s', 0) + el
        pf.setdefault('runs', []).append(dict(status=status, wall_s=el, peak_additional_rss=self.peak_additional_rss, **kw))
        self.event('RUN_END', fixture=run.fixture, status=status, wall_s=el, peak_additional_rss=self.peak_additional_rss)
        return el


# SA-011 Checkpoint 3 (decision of 2026-12-07 on Checkpoint 2, s.7): a NEW cumulative ledger, separate from the closed CP2
# ledger. M only: no contact-response RHS, no reduced factorisations, no refined monolithic references are authorised.
CP3_CAPS = dict(CAPS,
                common_mesh_assemblies=16, direct_pair_factorisations=300, production_manual_total=12,
                production_manual_per_fixture=12, mesh_levels_per_fixture=3, map_candidates=64, map_queries=63,
                exhaustive_candidates_max=16, exhaustive_candidates_min=2, exhaustive_pairs_per_fixture_mesh=120,
                contact_response_rhs=0, reduced_pair_factorisations=0, refined_monolithic_references=0,
                independent_fvm_cases=0, unique_contact_nodes_per_run=10 ** 12,
                preflight_memory_bytes=6 * GIB, rss_additional_bytes=8 * GIB, fixture_run_seconds=30 * 60,
                total_compute_seconds=2 * 3600)
CP3_COUNTERS = ('common_mesh_assemblies', 'direct_pair_factorisations', 'production_manual_total', 'map_queries',
                'total_compute_seconds')


def cp3_ledger(path):
    return Ledger(path, caps=CP3_CAPS, schema='peoc.sa011.cp3_ledger/1', counters=CP3_COUNTERS)
