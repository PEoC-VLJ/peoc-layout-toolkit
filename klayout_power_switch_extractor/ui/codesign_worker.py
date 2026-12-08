"""Entry script of the Device + Metal3 co-design worker: `klayout_app -b -r codesign_worker.py` with PEOC_JOB set.
See codesign/job.py. Also runnable with a plain CPython that has the klayout module (scripted tests)."""
import os
import sys

_root = os.environ.get('PEOC_REPO_ROOT')
if _root and _root not in sys.path:
    sys.path.insert(0, _root)

from klayout_power_switch_extractor.codesign.job import worker_main  # noqa: E402

worker_main(os.environ['PEOC_JOB'])
