"""Controlled stand-in for `python -m klayout_power_switch_extractor.optimisation.workflow <config.json>` (rc6 G12 check).
NO optimisation, no solve. It implements the workflow's cancellation protocol:
* the cancel file is removed at start and checked only BETWEEN "solves" (each solve = sleep of cfg['stub_solve_s'] s);
* progress.json is rewritten after every solve; on cancellation result.json is written with termination CANCELLED and the
  process exits 0 (best incumbent kept, like the workflow).
cfg['stub_child'] = true starts a child process during the solves (like ngspice under the workflow); its pid is written to
<workdir>/stub_child_pid.txt and it is ended by the stub on a cooperative exit.
"""
import json
import subprocess
import sys
import time
from pathlib import Path


def main(cfg_path):
    cfg = json.loads(Path(cfg_path).read_text(encoding='utf8'))
    wd = Path(cfg['workdir']); wd.mkdir(parents=True, exist_ok=True)
    progress, cancel = Path(cfg['progress']), Path(cfg['cancel_file'])
    if cancel.exists():
        cancel.unlink()
    child = None
    if cfg.get('stub_child'):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(900)'],
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        (wd / 'stub_child_pid.txt').write_text(str(child.pid), encoding='utf8')
    (wd / 'stub_pid.txt').write_text(str(__import__('os').getpid()), encoding='utf8')
    seq, t0 = 0, time.time()
    while True:
        progress.write_text(json.dumps(dict(state='running', seq=seq, wall_s=time.time() - t0)), encoding='utf8')
        time.sleep(float(cfg.get('stub_solve_s', 0.3)))          # one "solve": the cancel file is not looked at meanwhile
        seq += 1
        if cancel.exists():
            res = dict(termination='CANCELLED', distinct_evaluations=seq, stub=True)
            (wd / 'result.json').write_text(json.dumps(res), encoding='utf8')
            progress.write_text(json.dumps(dict(state='finished', termination='CANCELLED', seq=seq)), encoding='utf8')
            if child is not None:
                child.kill(); child.wait(5)
            return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1]))
