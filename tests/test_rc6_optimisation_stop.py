"""rc6 G12 (assessor decision of 2026-12-06, rc6_GUI_implementation_assessment.md): bounded stop of a running optimisation
at KLayout exit, with a controlled stub of the workflow's cancellation protocol (tools/rc6/stubs/opt_cancel_stub.py; no
optimisation, no solve). Only the run's own process tree may end; an unrelated process stays alive."""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from klayout_power_switch_extractor.ui.process_stop import stop_process

STUB = Path(__file__).resolve().parents[1] / 'tools' / 'rc6' / 'stubs' / 'opt_cancel_stub.py'
FLAGS = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def alive(pid):
    if os.name == 'nt':
        out = subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0); return True
    except OSError:
        return False


def start(tmp_path, solve_s, child=False):
    wd = tmp_path / 'opt'; wd.mkdir()
    cfg = dict(workdir=str(wd), progress=str(wd / 'progress.json'), cancel_file=str(wd / 'CANCEL'), stub_solve_s=solve_s,
               stub_child=child)
    (wd / 'config.json').write_text(json.dumps(cfg), encoding='utf8')
    p = subprocess.Popen([sys.executable, str(STUB), str(wd / 'config.json')], creationflags=FLAGS)
    end = time.time() + 20
    while time.time() < end and not (wd / 'progress.json').is_file() or child and not (wd / 'stub_child_pid.txt').is_file():
        time.sleep(0.05)
    cancel = lambda: Path(cfg['cancel_file']).write_text('cancel requested from the KLayout dialog', encoding='utf8')
    return p, wd, cancel


def test_cooperative_cancellation_within_the_grace_period(tmp_path):
    p, wd, cancel = start(tmp_path, solve_s=0.3)
    rep = stop_process(p, request_cancel=cancel, grace_s=5.0)
    assert rep['state'] == 'cancelled_cooperatively' and rep['waited_s'] < 5.0 and rep['returncode'] == 0
    assert json.loads((wd / 'result.json').read_text(encoding='utf8'))['termination'] == 'CANCELLED'
    assert not alive(p.pid)


def test_long_solve_is_ended_after_the_grace_period_with_its_own_tree_only(tmp_path):
    unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], creationflags=FLAGS)
    try:
        p, wd, cancel = start(tmp_path, solve_s=600, child=True)
        child = int((wd / 'stub_child_pid.txt').read_text(encoding='utf8'))
        assert alive(child)
        t = time.time()
        rep = stop_process(p, request_cancel=cancel, grace_s=1.5)
        took = time.time() - t
        assert rep['state'] == 'terminated_after_grace' and 1.5 <= rep['waited_s'] and took < 15     # bounded
        assert (wd / 'CANCEL').is_file()                       # the cooperative request was made first
        assert not (wd / 'result.json').exists()               # the stub never reached its next cancellation check
        time.sleep(0.5)
        assert not alive(p.pid) and not alive(child)            # the run and its child
        assert alive(unrelated.pid)                             # nothing else
    finally:
        unrelated.kill(); unrelated.wait(10)


def test_already_ended_and_missing_process():
    assert stop_process(None)['state'] == 'already_ended'
    p = subprocess.Popen([sys.executable, '-c', 'pass'], creationflags=FLAGS); p.wait(20)
    assert stop_process(p, request_cancel=lambda: (_ for _ in ()).throw(AssertionError('not called')))['state'] == 'already_ended'


def test_failing_cancel_request_still_bounded(tmp_path):
    p, wd, _ = start(tmp_path, solve_s=600)
    rep = stop_process(p, request_cancel=lambda: 1 / 0, grace_s=0.5)
    assert rep['state'] == 'terminated_after_grace' and 'ZeroDivisionError' in rep['note'] and not alive(p.pid)
