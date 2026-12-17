"""Entry script of the Resistance Explorer worker: `klayout_app -b -r explorer_worker.py` with PEOC_JOB set.
See explorer_job.py. Runs in KLayout batch mode (no GUI, no user macros) with the GUI's own Python environment.
Also runnable with a plain CPython that has the klayout module (scripted tests): `python explorer_worker.py`."""
import os
import sys

_root = os.environ.get('PEOC_REPO_ROOT')
if _root and _root not in sys.path:
    sys.path.insert(0, _root)

from klayout_power_switch_extractor.ui.explorer_job import worker_main  # noqa: E402

worker_main(os.environ['PEOC_JOB'])
