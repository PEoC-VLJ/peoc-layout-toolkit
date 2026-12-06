"""rc6 G12: bounded stop of the optimisation process at KLayout exit (pure Python, no pya).

The optimisation workflow stops cooperatively when its cancel file exists, but it checks the file only between solves; one
solve may run up to its timeout (3600 s). At KLayout exit the cancellation is requested first (the workflow then writes its
result with termination CANCELLED); if the process has not ended within the grace period, the process and ONLY its own
descendants are terminated (Windows: taskkill /PID <pid> /T /F; elsewhere: kill of the process). Nothing else is touched.
"""
import os
import subprocess
import time

EXIT_GRACE_S = 5.0


def _alive(proc):
    try:
        return proc.poll() is None
    except Exception:
        return False


def _kill_tree(pid):
    if os.name == 'nt':
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        r = subprocess.run(['taskkill', '/PID', str(int(pid)), '/T', '/F'], capture_output=True, text=True, timeout=30,
                           creationflags=flags)
        return f'taskkill exit {r.returncode}'
    os.kill(int(pid), 9)
    return 'SIGKILL'


def stop_process(proc, *, request_cancel=None, grace_s=EXIT_GRACE_S, poll_s=0.1):
    """proc: subprocess.Popen of the optimisation run. request_cancel: callable writing the cancel file (the existing protocol).
    Returns a report dict: state = already_ended | cancelled_cooperatively | terminated_after_grace | still_running."""
    t0 = time.time()
    if proc is None or not _alive(proc):
        return dict(state='already_ended', waited_s=0.0, returncode=None if proc is None else proc.returncode)
    note = None
    if request_cancel is not None:
        try:
            request_cancel()
        except Exception as exc:
            note = f'cancel request failed: {type(exc).__name__}: {exc}'
    while time.time() - t0 < grace_s:
        if not _alive(proc):
            return dict(state='cancelled_cooperatively', waited_s=round(time.time() - t0, 2), returncode=proc.returncode, note=note)
        time.sleep(poll_s)
    try:
        how = _kill_tree(proc.pid)
    except Exception as exc:
        how = f'kill failed: {type(exc).__name__}: {exc}'
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(10)
    except Exception:
        pass
    return dict(state='terminated_after_grace' if not _alive(proc) else 'still_running', waited_s=round(time.time() - t0, 2),
                returncode=proc.returncode, method=how, note=note)
