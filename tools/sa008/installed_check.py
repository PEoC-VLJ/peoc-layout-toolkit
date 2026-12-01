"""Final delivery: verify the installation in the user's NORMAL KLayout configuration (nothing added to it).

    klayout_app.exe -e -rm tools/sa008/installed_check.py      (PEOC_REPO from the user environment)
    -> docs/SA-008/evidence/test_h_user_install.json

-rm scripts run before user autorun macros, so the check defers itself by 5 s with a timer and then reuses
fresh_launch_check.py (menu entry, dialog, tabs, package origin)."""
import os

import pya

_repo = os.environ.get('PEOC_REPO', '')
_chk = os.path.join(_repo, 'tools', 'sa008', 'fresh_launch_check.py')
_out = os.path.join(_repo, 'docs', 'SA-008', 'evidence', 'test_h_user_install.json')


def _run():
    g = {'__name__': '__peoc_check__'}
    src = open(_chk, encoding='utf8').read().replace("'docs/SA-008/evidence/test_h_fresh_launch.json'", "'docs/SA-008/evidence/test_h_user_install.json'")
    src = src.replace("'docs/SA-008/screenshots/raw/00_fresh_launch_dialog.png'", "'validation/sa008/user_install_dialog.png'")
    exec(src, g)


_peoc_install_timer = pya.QTimer()
_peoc_install_timer.setSingleShot(True)
_peoc_install_timer.timeout = _run
_peoc_install_timer.start(5000)
