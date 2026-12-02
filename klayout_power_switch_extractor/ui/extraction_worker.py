"""Entry script of the background extraction worker: `klayout_app -b -r extraction_worker.py` with PEOC_JOB set.
See extraction_job.py. Runs in KLayout batch mode (no GUI, no user macros) with the GUI's own Python environment."""
import os
import sys

_root = os.environ.get('PEOC_REPO_ROOT')
if _root and _root not in sys.path:
    sys.path.insert(0, _root)

from klayout_power_switch_extractor.ui.extraction_job import worker_main  # noqa: E402

worker_main(os.environ['PEOC_JOB'])
