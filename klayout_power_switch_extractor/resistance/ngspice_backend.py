"""Hash-pinned PSP/PEX DC adapter, without a substitute MOS law.

The adapter exports the actual passive FEM operator and verified LVS-bound PSP
instance into one SPICE circuit. ngspice owns the coupled nonlinear DC solve.
Execution requires independently supplied, hash-pinned ngspice and OSDI binaries.
Execution evidence and unit protocol tests are classified separately.
"""
from pathlib import Path
import hashlib
import json
import math
import os
import shutil
import subprocess
import re
from ..geometry.ihp_lvs import verify_pdk,sha256
from .mos_pex import network_fingerprint
from .spice_operator import export_passive_operator


class BackendUnavailable(RuntimeError):pass


def read_ascii_operating_point(path):
    lines=Path(path).read_text(encoding='utf8').splitlines()
    fields={line.split(':',1)[0].strip().lower():line.split(':',1)[1].strip()
            for line in lines if ':' in line}
    if fields.get('flags','real')!='real' or fields.get('plotname','').lower()=='constants':
        raise ValueError('Real DC operating point required; constants/complex plot is not a solve')
    if int(fields.get('no. points','0'))!=1:raise ValueError('Exactly one DC operating point required')
    count=int(fields['no. variables']);start=next(i for i,line in enumerate(lines) if line.strip().lower()=='variables:')+1
    names=[]
    for i in range(count):
        fields_row=lines[start+i].split()
        if int(fields_row[0])!=i:raise ValueError('Invalid raw variable indexing')
        names.append(fields_row[1].lower())
    values_start=next(i for i,line in enumerate(lines) if line.strip().lower()=='values:')+1
    raw=[line.split() for line in lines[values_start:] if line.strip()]
    if not raw or raw[0][0]!='0':raise ValueError('Invalid DC point index')
    values=[float(x) for x in raw[0][1:]]+[float(x) for row in raw[1:] for x in row]
    if len(values)!=count or len(set(names))!=count or not all(math.isfinite(v) for v in values):
        raise ValueError('Incomplete, duplicate or nonfinite operating point')
    return dict(zip(names,values))


def component(network,node):
    adjacency={n:set() for n in network.nodes}
    for (a,b),g in network.edges.items():
        if g:adjacency[a].add(b);adjacency[b].add(a)
    seen={node};stack=[node]
    while stack:
        for other in adjacency[stack.pop()]:
            if other not in seen:seen.add(other);stack.append(other)
    return seen


def external_access_is_open(request):
    pins={n for d in request.devices for nodes in d.terminals.values() for n in nodes}
    source_component=component(request.network,request.network.source)
    drain_component=component(request.network,request.network.drain)
    return request.network.drain not in source_component and (
        not source_component.intersection(pins) or not drain_component.intersection(pins))


class NgspicePspBackend:
    def __init__(self,pdk_root,*,executable=None,osdi=None,expected_version=None,osdi_build_manifest=None,runtime_artifacts=()):
        self.pdk_root=Path(pdk_root).resolve();self.executable=executable;self.osdi=osdi
        self.expected_version=expected_version
        self.osdi_build_manifest=osdi_build_manifest
        self.runtime_artifacts=tuple(runtime_artifacts)

    def availability(self):
        missing=[]
        if self.executable is None or not Path(self.executable.path).is_file():missing.append('hash-pinned ngspice executable')
        if not self.expected_version:missing.append('exact ngspice version')
        if self.osdi is None or not Path(self.osdi.path).is_file():missing.append('PSP103 OSDI binary with reviewed build provenance')
        if self.osdi_build_manifest is None or not Path(self.osdi_build_manifest.path).is_file():missing.append('hash-pinned OSDI compiler/source/ABI build manifest')
        return dict(available=not missing,missing=missing,terminal_ron_ohm=None,
                    status='READY_FOR_NATIVE_VALIDATION' if not missing else 'BLOCKED_DEPENDENCIES')

    def _validate(self,request,ports):
        request.validate();metadata=verify_pdk(self.pdk_root)
        if len(request.devices)!=1:raise NotImplementedError('Validate the single-NMOS pilot before multiple fingers')
        device=request.devices[0]
        if device.model_key!='sg13_lv_nmos' or not device.network_sha256 or not device.lvs_database_sha256:
            raise ValueError('Official LVS-bound, fingerprinted single LV NMOS required')
        if device.network_sha256!=network_fingerprint(request.network):raise ValueError('Stale PEX node binding')
        if device.pdk_lvs_rule.sha256!=metadata['files']['lvs/rule_decks/mos_extraction.lvs']['sha256']:
            raise ValueError('MOS recognition rule is not the pinned official IHP rule')
        corners=set(re.findall(r'^\.lib\s+(mos_\w+)',(self.pdk_root/'ngspice/models/cornerMOSlv.lib').read_text(),re.M|re.I))
        if request.models.pdk_revision!=metadata['commit'] or request.models.corner not in corners:
            raise ValueError('Pinned PDK revision/corner required')
        for key,value in [('width',device.width_um),('length',device.length_um)]:
            low,high=metadata['model_validity_um'][key]
            if value<low-1e-12 or value>high+1e-12:raise ValueError('Outside official PSP model validity range: '+key)
        if any(len(nodes)!=1 for nodes in device.terminals.values()):raise NotImplementedError('Single physical anchor per intrinsic pin in first pilot')
        if set(ports)!={'G','D','S','B'} or ports['S']!=request.network.source or ports['D']!=request.network.drain:
            raise ValueError('Explicit external G/D/S/B ports required')
        if not set(ports.values())<=request.terminal_biases_v.keys():raise ValueError('Every external terminal requires an applied DC bias')
        for terminal,node in ports.items():
            if device.terminals[terminal][0] not in component(request.network,node):
                raise ValueError('External port does not reach its LVS-bound intrinsic terminal: '+terminal)
        if set(device.geometry_parameters)!={'AS','AD','PS','PD'}:
            raise ValueError('LVS diffusion areas/perimeters are required; PSP defaults are not inferred')
        if not all(math.isfinite(v) and v>=0 for v in device.geometry_parameters.values()):raise ValueError('Invalid extracted diffusion geometry')
        mapping=request.network.provenance.get('passive_layer_mapping')
        metal_layers={'8/0','10/0','30/0','50/0','67/0','126/0','134/0'}
        if mapping is None or not set(mapping['layers'])<=metal_layers or any(r['cut']=='6/0' for r in mapping['bridges']):
            raise ValueError('Pilot PSP/PEX partition requires metal/intermetal vias only; semiconductor Contact/diffusion belongs to the compact model partition')
        return metadata,device

    def prepare(self,request,output_dir,*,external_ports):
        metadata,device=self._validate(request,external_ports)
        out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
        # Relative official include names resolve here without altering model files.
        for path in (self.pdk_root/'ngspice/models').glob('*.lib'):shutil.copyfile(path,out/path.name)
        if self.osdi is not None:
            self.osdi.verify();shutil.copyfile(self.osdi.path,out/'psp103.osdi')
        network=request.network
        active=set()
        for node in request.terminal_biases_v:active.update(component(network,node))
        lines=['* PEoC single-NMOS PSP/PEX pilot: NOT silicon-validated R_ON',
               f'.lib "cornerMOSlv.lib" {request.models.corner}',f'.temp {request.temperature_c:.17g}',
               '.options reltol=1e-8 abstol=1e-15 vntol=1e-10']
        operator_lines,passivity=export_passive_operator(active,network.edges)
        lines.extend(operator_lines)
        for node,voltage in sorted(request.terminal_biases_v.items()):lines.append(f'Vbias{node} n{node} 0 {voltage:.17g}')
        for terminal in ('D','G','S','B'):
            node=device.terminals[terminal][0]
            lines.append(f'Vsense_{terminal} n{node} intrinsic_{terminal} 0')
        params=device.geometry_parameters
        lines.append('XPEOC intrinsic_D intrinsic_G intrinsic_S intrinsic_B sg13_lv_nmos '
            f'w={device.width_um:.17g}u l={device.length_um:.17g}u ng=1 '
            f'as={params["AS"]*1e-12:.17g} ad={params["AD"]*1e-12:.17g} '
            f'ps={params["PS"]*1e-6:.17g} pd={params["PD"]*1e-6:.17g}')
        lines.append('.end')
        (out/'coupled.cir').write_text('\n'.join(lines)+'\n',encoding='ascii')
        (out/'driver.cir').write_text('* OSDI must be loaded before sourcing the coupled circuit\n.control\n'
            'pre_osdi psp103.osdi\nsource coupled.cir\nop\nset filetype=ascii\nwrite operating_point.raw all\nquit\n.endc\n.end\n',encoding='ascii')
        (out/'spinit').write_text('',encoding='ascii')
        record=dict(status='PREPARED_NOT_EXECUTED',availability=self.availability(),pdk_commit=metadata['commit'],
            corner=request.models.corner,network_sha256=network_fingerprint(network),lvs_database_sha256=device.lvs_database_sha256,
            deck_sha256=sha256(out/'coupled.cir'),external_ports=external_ports,temperature_c=request.temperature_c,
            excluded_floating_metal_nodes=len(network.nodes-active),passivity=passivity,
            resistance_partition=dict(pex='physical metal sheets and intermetal cuts only',
                psp='unchanged official intrinsic, diffusion and junction parameters; AS/AD/PS/PD from LVS',
                excluded_from_pex=['Activ diffusion','Gate/poly','Contact 6/0 device landing resistance'],
                landing='ideal zero-resistance Metal1-to-model pin; not calibrated contact de-embedding'),
            warnings=['Signed FEM algebraic conductances are preserved; these are not negative material resistivities.',
                      'Ideal LVS-verified metal-to-device anchors; contact/diffusion model partition needs calibration.',
                      'No independent SPICE baseline or silicon validation is implied by preparation.'],terminal_ron_ohm=None)
        (out/'preparation.json').write_text(json.dumps(record,indent=2),encoding='utf8')
        return record

    def evaluate_operating_point(self,request,raw,*,relative_tolerance=1e-6):
        if not all(math.isfinite(v) for v in raw.values()):raise ValueError('Nonfinite DC operating point')
        network=request.network;device=request.devices[0]
        values={n:raw[f'v(n{n})'] for n in network.nodes if f'v(n{n})' in raw}
        needed={n for nodes in device.terminals.values() for n in nodes}|set(request.terminal_biases_v)
        for node in request.terminal_biases_v:needed.update(component(network,node))
        if not needed<=values.keys():raise ValueError('Missing physical DC nodes')
        currents={n:0. for n in values};passive_power=0.
        for (a,b),g in network.edges.items():
            if a in values and b in values:
                current=g*(values[a]-values[b]);currents[a]+=current;currents[b]-=current
                passive_power+=g*(values[a]-values[b])**2
        branch={t:raw[f'i(vsense_{t.lower()})'] for t in ('D','G','S','B')}
        device_power=0.
        for terminal,current in branch.items():
            node=device.terminals[terminal][0];currents[node]+=current;device_power+=values[node]*current
        external_power=0.;supplies={}
        for node,bias in request.terminal_biases_v.items():
            if abs(values[node]-bias)>1e-8*max(1,abs(bias)):raise ArithmeticError('Applied bias mismatch')
            current=raw[f'i(vbias{node})'];currents[node]+=current;supplies[node]=-current;external_power-=bias*current
        scale=max([abs(x) for x in branch.values()]+[abs(x) for x in supplies.values()]+[1e-30])
        kcl=max(max(abs(x) for x in currents.values()),abs(sum(branch.values())))/scale
        power_error=abs(passive_power+device_power-external_power)/max(abs(external_power),abs(device_power)+abs(passive_power),1e-30)
        if kcl>relative_tolerance or power_error>relative_tolerance:raise ArithmeticError('Coupled KCL/power balance failed')
        local={t:values[device.terminals[t][0]] for t in ('D','G','S','B')}
        drain_current=supplies[network.drain];vds=values[network.drain]-values[network.source]
        return dict(status='DC_BALANCE_CHECKED',terminal_current_a=drain_current,
            terminal_secant_resistance_ohm=vds/drain_current if drain_current else None,
            intrinsic_transistor_ron_ohm=None,terminal_ron_ohm=None,
            local_vgs_v=local['G']-local['S'],local_vds_v=local['D']-local['S'],local_vbs_v=local['B']-local['S'],
            four_terminal_currents_a=branch,passive_power_w=passive_power,device_power_w=device_power,
            local_terminal_voltages_v=local,
            external_power_w=external_power,kcl_relative_error=kcl,power_relative_error=power_error,
            classification='dc_balance_checks_only_not_proof_of_simulator_execution')

    def solve_dc(self,request,output_dir,*,external_ports,timeout_seconds=120):
        request.validate()
        if (len(request.devices)!=1 and not getattr(self,'supports_multifinger',False)) or any(not d.network_sha256 or not d.lvs_database_sha256 for d in request.devices):
            raise ValueError('Verified single-device LVS/PEX binding required before coupled access classification')
        if external_access_is_open(request):
            return dict(status='OPEN',terminal_current_a=0.,terminal_secant_resistance_ohm=None,
                terminal_ron_ohm=None,intrinsic_transistor_ron_ohm=None,scope='External metal terminal has no path to any recognized MOS pin')
        if not self.availability()['available']:raise BackendUnavailable(json.dumps(self.availability()))
        self.executable.verify();self.osdi.verify()
        for artifact in self.runtime_artifacts:artifact.verify()
        self.osdi_build_manifest.verify()
        build=json.loads(Path(self.osdi_build_manifest.path).read_text(encoding='utf8'))
        if build.get('osdi_sha256')!=self.osdi.sha256 or build.get('pdk_commit')!=request.models.pdk_revision or build.get('pdk_manifest_sha256')!=sha256(self.pdk_root/'manifest.json') or not all(build.get(k) for k in ('compiler_version','target_abi','source_sha256')):
            raise ValueError('OSDI build provenance does not match pinned model/binary')
        source_entry=build.get('source_entry','verilog-a/psp103/psp103.va')
        if source_entry not in ('verilog-a/psp103/psp103.va','verilog-a/psp103/psp103_nqs.va'):
            raise ValueError('Unsupported official PSP compilation entry')
        source=self.pdk_root/source_entry
        if build['source_sha256']!=sha256(source):raise ValueError('OSDI source hash mismatch')
        if request.models.simulator!='ngspice' or request.models.simulator_version!=self.expected_version:
            raise ValueError('Request simulator/version does not match execution pin')
        version=subprocess.run([self.executable.path,'--version'],capture_output=True,text=True,timeout=20)
        if self.expected_version not in version.stdout+version.stderr:raise ValueError('ngspice version mismatch')
        self.prepare(request,output_dir,external_ports=external_ports)
        out=Path(output_dir).resolve();env=dict(os.environ,SPICE_USERINIT_DIR=str(out),SPICE_SCRIPTS=str(out))
        startup=None
        if os.name=='nt':
            startup=subprocess.STARTUPINFO();startup.dwFlags|=subprocess.STARTF_USESHOWWINDOW;startup.wShowWindow=0
        run=subprocess.run([self.executable.path,'-n','-b','driver.cir'],cwd=out,env=env,capture_output=True,
                           timeout=timeout_seconds,startupinfo=startup)
        (out/'simulator_stdout.log').write_bytes(run.stdout);(out/'simulator_stderr.log').write_bytes(run.stderr)
        from .ngspice_diagnostics import classify_ngspice_output
        diagnostics=classify_ngspice_output(run.stdout.decode('utf8','replace'),run.stderr.decode('utf8','replace'))
        if run.returncode or not (out/'operating_point.raw').is_file():raise RuntimeError('ngspice/PSP DC execution failed; no replacement model used')
        result=self.evaluate_operating_point(request,read_ascii_operating_point(out/'operating_point.raw'))
        result['simulator_diagnostics']=diagnostics
        raw=read_ascii_operating_point(out/'operating_point.raw')
        import csv
        with (out/'interconnect_branches.csv').open('w',newline='',encoding='utf8') as stream:
            writer=csv.writer(stream);writer.writerow(['node_a','node_b','algebraic_conductance_S','current_A_a_to_b','algebraic_power_W'])
            for (a,b),g in sorted(request.network.edges.items()):
                if f'v(n{a})' in raw and f'v(n{b})' in raw:
                    delta=raw[f'v(n{a})']-raw[f'v(n{b})'];writer.writerow([a,b,g,g*delta,g*delta*delta])
        result.update(executable_sha256=self.executable.sha256,osdi_sha256=self.osdi.sha256,
                      simulator_exit_code=run.returncode,
                      output_sha256={p.name:sha256(p) for p in out.iterdir() if p.is_file()},
                      network_sha256=network_fingerprint(request.network),geometry_sha256=request.network.provenance['geometry_sha256'],
                      profile_sha256=request.network.provenance['profile_sha256'],
                      passive_material_mapping=request.network.provenance['passive_layer_mapping'],
                      external_contact_footprints=request.network.provenance['electrodes'],
                      auxiliary_contact_footprints=request.network.provenance.get('auxiliary_electrodes',{}),
                      runtime_artifact_sha256={Path(a.path).name:a.sha256 for a in self.runtime_artifacts},
                      status='COUPLED_DC_PILOT_UNVALIDATED',classification='executed_psp_dc_pilot_requires_independent_baseline_and_physical_validation',
                      pdk_commit=request.models.pdk_revision,corner=request.models.corner,simulator_version=self.expected_version)
        (out/'coupled_result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
        return result
