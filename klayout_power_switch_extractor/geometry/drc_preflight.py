"""Pinned official main-rule DRC, distinct from LVS and electrical verification."""
from pathlib import Path
import json,hashlib,subprocess,os,xml.etree.ElementTree as ET


def run_drc_preflight(gds,rule_root,klayout,output_dir,*,timeout_seconds=240):
    root=Path(rule_root).resolve();meta=json.loads((root/'manifest.json').read_text());out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
    def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for name,record in meta['files'].items():
        p=(root/name).resolve()
        if not p.is_relative_to(root) or sha(p)!=record['sha256']:raise ValueError('Official DRC rule closure hash mismatch')
    gds=Path(gds).resolve();before=sha(gds);home=out/'home';home.mkdir();deck=root/'tech/drc/ihp-sg13g2.drc';rules=root/'tech/drc/rule_decks/sg13g2_tech_default.json'
    command=[str(klayout),'-b','-r',str(deck)]
    for key,value in dict(input=str(gds),report=str(out/'report.lyrdb'),log=str(out/'drc.log'),drc_json=str(rules),drc_json_default=str(rules),run_mode='flat',threads='1').items():command+=['-rd',key+'='+value]
    startup=None
    if os.name=='nt':startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
    try:
        p=subprocess.run(command,cwd=out,env=dict(os.environ,KLAYOUT_HOME=str(home),KLAYOUT_PATH=str(home)),capture_output=True,timeout=timeout_seconds,startupinfo=startup)
        (out/'stdout.log').write_bytes(p.stdout);(out/'stderr.log').write_bytes(p.stderr)
        completed=p.returncode==0 and (out/'report.lyrdb').exists()
        count=len(ET.parse(out/'report.lyrdb').findall('.//items/item')) if completed else None
        result=dict(status=('VIOLATIONS' if count else 'PREFLIGHT_NO_VIOLATIONS') if completed else 'DRC_ERROR',executed=completed,process_exit_code=p.returncode,violation_count=count)
    except subprocess.TimeoutExpired:result=dict(status='DRC_TIMEOUT',executed=False,violation_count=None)
    if sha(gds)!=before:raise IOError('GDS changed during DRC')
    result.update(gds_sha256=before,pdk_commit=meta['commit'],rule_manifest_sha256=sha(root/'manifest.json'),
        command=command,scope='official main tables with FEOL/BEOL/angle/offgrid/pin/default recommendations; no foundry signoff claim',
        distinction='DRC is geometric rule checking; LVS recognition and electrical model validation are separate')
    (out/'drc_result.json').write_text(json.dumps(result,indent=2));return result
