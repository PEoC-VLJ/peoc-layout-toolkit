"""Fresh SPICE replay and ten independent local-bias PSP references."""
from pathlib import Path
import json,os,subprocess,uuid
from .ngspice_backend import read_ascii_operating_point
from .ngspice_diagnostics import classify_ngspice_output
from ..geometry.ihp_lvs import sha256,verify_pdk


def verify_multifinger_dc(backend,output_dir):
    out=Path(output_dir);result=json.loads((out/'coupled_result.json').read_text())
    if not result.get('spice_executed'):raise ValueError('No executed multifinger PSP solution to verify')
    verify_pdk(backend.pdk_root)
    for a in (backend.executable,backend.osdi,backend.osdi_build_manifest,*backend.runtime_artifacts):a.verify()
    for n,h in result['output_sha256'].items():
        if Path(n).name!=n or sha256(out/n)!=h:raise ValueError('Exported multifinger artifact changed')
    tag=uuid.uuid4().hex[:8];created=[]
    def run(source,label):
        driver=f'verify_{tag}_{label}_driver.cir';raw=f'verify_{tag}_{label}.raw';created.extend([driver,raw])
        (out/driver).write_text('* Independent same-model check\n.control\npre_osdi psp103.osdi\nsource '+source+'\nop\nset filetype=ascii\nwrite '+raw+' all\nquit\n.endc\n.end\n')
        startup=None
        if os.name=='nt':startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
        p=subprocess.run([backend.executable.path,'-n','-b',driver],cwd=out,env=dict(os.environ,SPICE_USERINIT_DIR=str(out),SPICE_SCRIPTS=str(out)),capture_output=True,timeout=180,startupinfo=startup)
        for label2,data in [('stdout',p.stdout),('stderr',p.stderr)]:
            name=f'verify_{tag}_{label}_{label2}.log';(out/name).write_bytes(data);created.append(name)
        classify_ngspice_output(p.stdout.decode(errors='replace'),p.stderr.decode(errors='replace'))
        if p.returncode:raise RuntimeError('Independent multifinger reference failed')
        return read_ascii_operating_point(out/raw)
    original=read_ascii_operating_point(out/'operating_point.raw');replay=run('coupled.cir','replay')
    if set(original)!=set(replay):raise ArithmeticError('Independent replay vector mismatch')
    delta=max(abs(original[k]-replay[k]) for k in original)
    if delta>1e-9:raise ArithmeticError('Independent replay voltage/current mismatch')
    lines=(out/'coupled.cir').read_text().splitlines();solo=['* Separate ten-MOS local-bias baseline, no PEX, SAME PSP']
    solo.extend(line for line in lines if line.startswith(('.lib ','.temp ','.options ')))
    for i,finger in enumerate(result['fingers']):
        for t,value in finger['local_voltages_v'].items():solo.append(f'Vlocal{i}_{t} f{i}_{t} 0 {value:.17g}')
    solo.extend(line for line in lines if line.startswith('XPEOC'));solo.append('.end')
    name=f'verify_{tag}_local_devices.cir';(out/name).write_text('\n'.join(solo)+'\n');created.append(name);ref=run(name,'local')
    errors=[]
    for i,finger in enumerate(result['fingers']):
        errors.append(abs(-ref[f'i(vlocal{i}_d)']-finger['currents_a']['D'])/max(abs(finger['currents_a']['D']),1e-12))
    if max(errors)>1e-5:raise ArithmeticError('Local-bias finger reference disagreement')
    record=dict(status='VERIFIED_AGAINST_SAME_PSP_REFERENCE',replay_vector_count=len(original),replay_max_absolute_delta=delta,
        local_finger_relative_errors=errors,scope='independent circuit processes using the SAME PSP; not independent semiconductor model or silicon validation',
        evidence_sha256={n:sha256(out/n) for n in created})
    (out/('verification_'+tag+'.json')).write_text(json.dumps(record,indent=2));return record
