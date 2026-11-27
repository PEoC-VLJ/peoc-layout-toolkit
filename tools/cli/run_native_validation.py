"""Run the dev3 native macro with a fresh, Tip-suppressed isolated profile."""


# Locate the canonical project both in the repository and in a flat release ZIP.
import sys as _sys
from pathlib import Path as _ProjectPath
_PROJECT_ROOT = next(p for p in _ProjectPath(__file__).resolve().parents if (p / "pyproject.toml").is_file())
for _folder in ("", "src", "klayout_power_switch_extractor", "tools/packaging", "tools/install", "tools/cli"):
    _location = str(_PROJECT_ROOT / _folder)
    if _location not in _sys.path: _sys.path.insert(0,_location)

from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess


def run_native(klayout,work_dir,*,mode='viewer',timeout_seconds=120,macro_name='KLAYOUT_DEV3_CHECK.py'):
    executable=Path(klayout).resolve();out=Path(work_dir).resolve();source=_PROJECT_ROOT
    if not executable.is_file():raise FileNotFoundError(executable)
    if out.is_relative_to(executable.parent) or out.is_relative_to(Path.home()/'KLayout'):
        raise ValueError('Use an isolated test directory outside the real KLayout installation/profile')
    out.mkdir(parents=True,exist_ok=False);home=out/'home';home.mkdir()
    config=home/'klayoutrc'
    config.write_text('<?xml version="1.0"?><config><tip-window-hidden>editor-mode=0,only-top-level-shown-by-default=0</tip-window-hidden><full-hierarchy-new-cell>true</full-hierarchy-new-cell></config>',encoding='utf8')
    if macro_name not in ('KLAYOUT_DEV3_CHECK.py','KLAYOUT_DEV4_CHECK.py','KLAYOUT_DEV5_CHECK.py'):raise ValueError('Unknown native regression macro')
    from project_paths import source_file
    report=out/'native_report.json';macro=source_file(source,macro_name)
    bootstrap=out/'bootstrap.py'
    bootstrap.write_text('import os,traceback,json,sys\n'
        'sys.path[:0]=[os.environ["PEOC_NATIVE_SOURCE"],os.path.join(os.environ["PEOC_NATIVE_SOURCE"],"src")]\n'
        'open(os.environ["PEOC_TEST_OUTPUT"]+".boot","w").write("bootstrap entered")\n'
        'try:\n exec(compile(open(os.environ["PEOC_NATIVE_MACRO"],encoding="utf8").read(),os.environ["PEOC_NATIVE_MACRO"],"exec"))\n'
        'except BaseException:\n open(os.environ["PEOC_TEST_OUTPUT"],"w").write(json.dumps({"status":"failed","error":traceback.format_exc()}))\n import pya\n pya.Application.instance().exit(2)\n',encoding='utf8')
    env=dict(os.environ,KLAYOUT_HOME=str(home),KLAYOUT_PATH=str(home),PEOC_NATIVE_SOURCE=str(source),
             PEOC_TEST_OUTPUT=str(report),PEOC_NATIVE_MACRO=str(macro),PYTHONDONTWRITEBYTECODE='1')
    for key in ('PYTHONHOME','PYTHONPATH','KLAYOUT_PYTHONPATH'):env.pop(key,None)
    startup=None
    if os.name=='nt':
        startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
    try:
        run=subprocess.run([str(executable),'-c',str(config),'-t','-ne' if mode=='viewer' else '-e','-rx','-r',str(bootstrap)],
            cwd=executable.parent,env=env,capture_output=True,timeout=timeout_seconds,startupinfo=startup)
        (out/'stdout.log').write_bytes(run.stdout);(out/'stderr.log').write_bytes(run.stderr)
        result=json.loads(report.read_text(encoding='utf8')) if report.exists() else dict(status='macro_not_entered')
        passed=run.returncode==0 and result.get('status')=='passed'
        result.update(native_process_exit_code=run.returncode,passed=passed)
        if run.returncode != 0:
            result['failure_class']='python_exception' if result.get('error') else 'native_exit_without_python_exception'
    except subprocess.TimeoutExpired:
        result=dict(status='timeout',passed=False,timeout_seconds=timeout_seconds,
                    bootstrap_entered=Path(str(report)+'.boot').exists())
        result['failure_class']='harness_timeout'
        if report.exists():result['last_macro_report']=json.loads(report.read_text(encoding='utf8'))
    result.update(mode=mode,isolated_home=str(home),macro_sha256=hashlib.sha256(macro.read_bytes()).hexdigest(),
                  executable_sha256=hashlib.sha256(executable.read_bytes()).hexdigest())
    (out/'validation.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--klayout',required=True);parser.add_argument('--work-dir',required=True)
    parser.add_argument('--mode',choices=['viewer','editor'],default='viewer');parser.add_argument('--timeout',type=float,default=120)
    parser.add_argument('--macro',choices=['KLAYOUT_DEV3_CHECK.py','KLAYOUT_DEV4_CHECK.py','KLAYOUT_DEV5_CHECK.py'],default='KLAYOUT_DEV3_CHECK.py')
    args=parser.parse_args();result=run_native(args.klayout,args.work_dir,mode=args.mode,timeout_seconds=args.timeout,macro_name=args.macro)
    print(json.dumps(result,indent=2));return 0 if result['passed'] else 1


if __name__=='__main__':raise SystemExit(main())
