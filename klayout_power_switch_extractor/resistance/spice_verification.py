"""Independent process replay and MOS-only baseline, using the same PSP model.

This verifies export/replay and numerical coupling, not an independent compact
model or silicon. A verified result must retain that explicit scope.
"""
from pathlib import Path
import json,os,subprocess,hashlib,uuid
from .ngspice_backend import read_ascii_operating_point


def verify_exported_dc(backend,output_dir):
    out=Path(output_dir).resolve();result=json.loads((out/'coupled_result.json').read_text(encoding='utf8'))
    for name,digest in result['output_sha256'].items():
        if Path(name).name!=name:raise ValueError('Unsafe exported artifact path')
        if hashlib.sha256((out/name).read_bytes()).hexdigest()!=digest:raise ValueError('Exported artifact changed: '+name)
    for artifact in (backend.executable,backend.osdi,backend.osdi_build_manifest,*backend.runtime_artifacts):artifact.verify()
    from ..geometry.ihp_lvs import verify_pdk
    metadata=verify_pdk(backend.pdk_root)
    for name,record in metadata['files'].items():
        if name.startswith('ngspice/models/'):
            if hashlib.sha256((out/Path(name).name).read_bytes()).hexdigest()!=record['sha256']:
                raise ValueError('Exported model differs from pinned official source')
    if result['executable_sha256']!=backend.executable.sha256 or result['osdi_sha256']!=backend.osdi.sha256:raise ValueError('Replay backend differs from executed backend')
    tag=uuid.uuid4().hex[:12];names=[]
    def run(source,label):
        driver=f'verify_{tag}_{label}.cir';raw=f'verify_{tag}_{label}.raw';names.extend([driver,raw])
        (out/driver).write_text('* independent same-model reference verification\n.control\npre_osdi psp103.osdi\nsource '+source+'\nop\nset filetype=ascii\nwrite '+raw+' all\nquit\n.endc\n.end\n',encoding='ascii')
        startup=None
        if os.name=='nt':
            startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
        p=subprocess.run([backend.executable.path,'-n','-b',driver],cwd=out,
            env=dict(os.environ,SPICE_USERINIT_DIR=str(out),SPICE_SCRIPTS=str(out)),capture_output=True,timeout=120,startupinfo=startup)
        for suffix,data in [('stdout',p.stdout),('stderr',p.stderr)]:
            name=f'verify_{tag}_{label}_{suffix}.log';(out/name).write_bytes(data);names.append(name)
        if p.returncode:raise RuntimeError('Independent ngspice verification process failed')
        return read_ascii_operating_point(out/raw)
    original=read_ascii_operating_point(out/'operating_point.raw');replay=run('coupled.cir','replay')
    if set(original)!=set(replay):raise ValueError('Independent replay vector set mismatch')
    delta=max(abs(original[k]-replay[k]) for k in original)
    if delta>1e-10:raise ArithmeticError('Independent netlist replay does not match')
    ports=json.loads((out/'preparation.json').read_text())['external_ports']
    actual_current=-original[f'i(vbias{ports["D"]})']
    actual_vds=original[f'v(n{ports["D"]})']-original[f'v(n{ports["S"]})']
    if abs(actual_current-result['terminal_current_a'])>1e-12*max(1,abs(actual_current)):
        raise ValueError('Reported external current differs from executed RAW')
    if actual_current and abs(actual_vds/actual_current-result['terminal_secant_resistance_ohm'])>1e-8*max(1,abs(actual_vds/actual_current)):
        raise ValueError('Reported secant resistance differs from executed RAW')
    for t,value in result['local_terminal_voltages_v'].items():
        if abs(original['v(intrinsic_'+t.lower()+')']-value)>1e-10:raise ValueError('Local terminal voltage differs from executed RAW')
        if abs(original['i(vsense_'+t.lower()+')']-result['four_terminal_currents_a'][t])>1e-12:
            raise ValueError('Reported device current differs from executed RAW')
    deck=(out/'coupled.cir').read_text();instance=next(line for line in deck.splitlines() if line.startswith('XPEOC '))
    definitions='\n'.join(line for line in deck.splitlines() if line.startswith(('.lib ','.temp ','.options ')))
    solo='verify_'+tag+'_mos_device.cir';names.append(solo)
    text='* MOS-only at actual local terminal biases; same official PSP\n'+definitions+'\n'
    text+='\n'.join(f'V{t} intrinsic_{t} 0 {v:.17g}' for t,v in result['local_terminal_voltages_v'].items())+'\n'+instance+'\n.end\n'
    (out/solo).write_text(text,encoding='ascii');baseline=run(solo,'mos')
    current=-baseline['i(vd)'];relative=abs(current-result['four_terminal_currents_a']['D'])/max(abs(current),1e-30)
    if relative>1e-6:raise ArithmeticError('Independent MOS-only local-bias baseline mismatch')
    record=dict(status='VALIDATED_AGAINST_REFERENCE',scope='independent process and MOS-only circuit using the SAME official model; not independent model or silicon validation',
        replay_vector_count=len(original),max_replay_absolute_delta=delta,mos_only_relative_current_delta=relative,
        independent_process_exit_codes=[0,0],evidence_sha256={n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in names})
    (out/('verification_'+tag+'.json')).write_text(json.dumps(record,indent=2),encoding='utf8');return record
