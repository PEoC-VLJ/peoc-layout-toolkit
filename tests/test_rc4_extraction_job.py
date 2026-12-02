"""rc4: the background extraction worker computes exactly what the in-process dialog path computes.

The dialog sends the job to `klayout_app -b` (same Python as the GUI); here the same `compute` / `worker_main` functions
run in the test interpreter with klayout.db, which is the identical code path apart from the process boundary."""
import json
import pickle
from pathlib import Path

import pytest

from klayout_power_switch_extractor.ui.extraction_job import compute, worker_main
from klayout_power_switch_extractor.resistance.probe_extraction import extract_probe_resistance, ProbeSpec
from klayout_power_switch_extractor.profiles.canonical import load_canonical

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'Examples/sa002_demo/drain_bus_probes.gds'


def job(tmp_path, **kw):
    j = dict(mode='passive', gds=str(DEMO), source_path=str(DEMO), cell='TOP', tech_key='sg13g2:target', probe_a=['9000/0', 'Metal2'],
             probe_b=['9001/0', 'Metal1'], mesh_um=0.1, method='direct', common=False, excitation={'current_a': 1e-3},
             result=str(tmp_path / 'result.pkl'), error=str(tmp_path / 'error.txt'), status=str(tmp_path / 'status.txt'))
    j.update(kw)
    return j


def test_compute_equals_in_process_extraction(tmp_path):
    import klayout.db as db
    stages = []
    p = compute(job(tmp_path), status=stages.append)
    ly = db.Layout(); ly.read(str(DEMO))
    ref = extract_probe_resistance(ly, load_canonical(value_set='target'), ProbeSpec('9000/0', 'Metal2'), ProbeSpec('9001/0', 'Metal1'),
                                   cell_name='TOP', mesh_size_um=0.1, method='direct', excitation={'current_a': 1e-3}, keep_fields=True)
    assert p['extraction']['resistance']['R_eff_ohm'] == ref['resistance']['R_eff_ohm'] == pytest.approx(8.171074, rel=1e-6)
    assert p['extraction']['_field'].field_id == ref['_field'].field_id          # bit-identical potentials, same metadata
    assert p['em']['status'] == p['extraction']['em_screening']['status'] and p['bottlenecks'] is not None
    assert p['head'].startswith('Passive resistance') and stages


def test_worker_main_writes_result_and_status(tmp_path):
    j = job(tmp_path); (tmp_path / 'job.json').write_text(json.dumps(j), encoding='utf8')
    worker_main(str(tmp_path / 'job.json'))
    assert (tmp_path / 'status.txt').read_text(encoding='utf8').endswith('DONE')
    with open(tmp_path / 'result.pkl', 'rb') as f:
        p = pickle.load(f)
    assert p['extraction']['resistance']['R_eff_ohm'] == pytest.approx(8.171074, rel=1e-6) and p['wall_s'] > 0
    # phase 2: the bottleneck report follows the result in its own file and equals the in-process report
    assert p['bottlenecks_pending'] and p['bottlenecks'] is None
    with open(tmp_path / 'bottlenecks.pkl', 'rb') as f:
        bn = pickle.load(f)
    ref = compute(job(tmp_path))['bottlenecks']
    assert bn['field_id'] == p['extraction']['_field'].field_id == ref['field_id']
    assert bn['bottlenecks']['rankings'] == ref['rankings'] and bn['bottlenecks']['interconnect_power_w'] == ref['interconnect_power_w']


def test_normalised_run_has_no_pending_bottleneck_report(tmp_path):
    j = job(tmp_path, excitation=None); (tmp_path / 'job.json').write_text(json.dumps(j), encoding='utf8')
    worker_main(str(tmp_path / 'job.json'))
    with open(tmp_path / 'result.pkl', 'rb') as f:
        p = pickle.load(f)
    assert not p['bottlenecks_pending'] and not (tmp_path / 'bottlenecks.pkl').exists()
    assert (tmp_path / 'status.txt').read_text(encoding='utf8').endswith('DONE')


def test_worker_failure_is_reported_not_raised(tmp_path):
    j = job(tmp_path, gds=str(tmp_path / 'missing.gds')); (tmp_path / 'job.json').write_text(json.dumps(j), encoding='utf8')
    worker_main(str(tmp_path / 'job.json'))
    assert (tmp_path / 'status.txt').read_text(encoding='utf8').endswith('FAILED')
    assert (tmp_path / 'error.txt').read_text(encoding='utf8').strip() and not (tmp_path / 'result.pkl').exists()
