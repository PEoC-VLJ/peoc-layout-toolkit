"""Ten explicit PSP instances, real FEM/via operators, no current-sharing assumption."""
from pathlib import Path
import json,math,shutil,csv
from .ngspice_backend import NgspicePspBackend,component,external_access_is_open
from .mos_pex import network_fingerprint
from .fem_certificate import certify_network
from .spice_operator import export_passive_operator
from ..geometry.ihp_lvs import verify_pdk,sha256


class MultifingerPspBackend(NgspicePspBackend):
    supports_multifinger=True

    def _validate(self,request,ports):
        request.validate();meta=verify_pdk(self.pdk_root);net=request.network;recognition=net.provenance.get('lvs_record',{})
        expected={r['device_id']:r for r in recognition.get('devices',[])}
        if not expected or set(expected)!={d.device_id for d in request.devices}:raise ValueError('Circuit must include every recognized LVS device once')
        if len(request.devices)!=len(expected):raise ValueError('Duplicate device identity')
        if recognition.get('gds_sha256')!=net.provenance.get('gds_sha256') or recognition.get('pdk_commit')!=meta['commit']:raise ValueError('LVS/GDS/PDK mismatch')
        if set(net.provenance.get('ideal_excitations',{}))!={'G','B'}:raise ValueError('Missing/floating G/B excitation')
        if request.models.corner not in ('mos_tt','mos_ff','mos_ss','mos_fs','mos_sf'):raise ValueError('Undeclared process corner')
        for d in request.devices:
            r=expected[d.device_id]
            if d.model_key!='sg13_lv_nmos' or d.network_sha256!=network_fingerprint(net) or d.lvs_database_sha256!=recognition['lvs_database_sha256']:
                raise ValueError('Stale or unrecognized finger binding')
            if (d.width_um,d.length_um)!=(r['width_um'],r['length_um']) or d.geometry_parameters!=r['parameters']:raise ValueError('LVS geometry was changed or aggregated')
            if d.terminals!=net.provenance['bound_device_nodes'][d.device_id]:raise ValueError('Finger terminals differ from verified physical/LVS binding')
            for key,value in [('width',d.width_um),('length',d.length_um)]:
                low,high=meta['model_validity_um'][key]
                if not low-1e-12<=value<=high+1e-12:raise ValueError('Finger outside official PSP validity')
        mapping=net.provenance['passive_layer_mapping']
        if not set(mapping['layers'])<={'8/0','10/0','30/0','50/0','67/0','126/0','134/0'} or any(r['cut']=='6/0' for r in mapping['bridges']):raise ValueError('Semiconductor/contact resistance cannot be silently included twice')
        if ports!={'S':net.source,'D':net.drain}:raise ValueError('Explicit external Source/Drain physical nodes required')
        return meta,None

    def prepare(self,request,output_dir,*,external_ports):
        meta,_=self._validate(request,external_ports);out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
        for p in (self.pdk_root/'ngspice/models').glob('*.lib'):shutil.copyfile(p,out/p.name)
        if self.osdi is not None:self.osdi.verify();shutil.copyfile(self.osdi.path,out/'psp103.osdi')
        net=request.network;active=set(net.nodes);certificate=certify_network(net,active)
        lines,passivity=export_passive_operator(active,net.edges,dense_limit=0,construction_certificate=certificate)
        lines=['* Real-layout multifinger PSP/PEX; explicit ideal G/B and semiconductor access unions',
            f'.lib "cornerMOSlv.lib" {request.models.corner}',f'.temp {request.temperature_c:.17g}',
            '.options reltol=1e-8 abstol=1e-15 vntol=1e-10']+lines
        for node,value in sorted(request.terminal_biases_v.items()):lines.append(f'Vbias{node} n{node} 0 {value:.17g}')
        for i,d in enumerate(request.devices):
            for t in ('D','G','S','B'):lines.append(f'Vsense_f{i}_{t} n{d.terminals[t][0]} f{i}_{t} 0')
            p=d.geometry_parameters
            lines.append(f'* LVS device {d.device_id}')
            lines.append(f'XPEOC{i} f{i}_D f{i}_G f{i}_S f{i}_B sg13_lv_nmos w={d.width_um:.17g}u l={d.length_um:.17g}u ng=1 rfmode=0 '
                f'as={p["AS"]*1e-12:.17g} ad={p["AD"]*1e-12:.17g} ps={p["PS"]*1e-6:.17g} pd={p["PD"]*1e-6:.17g}')
        (out/'coupled.cir').write_text('\n'.join(lines)+'\n.end\n',encoding='ascii')
        (out/'driver.cir').write_text('* Actual PSP must load before parsing\n.control\npre_osdi psp103.osdi\nsource coupled.cir\nop\nset filetype=ascii\nwrite operating_point.raw all\nquit\n.endc\n.end\n',encoding='ascii')
        (out/'spinit').write_text('')
        record=dict(status='PREPARED_NOT_EXECUTED',devices=len(request.devices),identities=[d.device_id for d in request.devices],
            passivity=passivity,gds_sha256=net.provenance['gds_sha256'],network_sha256=network_fingerprint(net),external_ports=external_ports,
            ideal_excitations=net.provenance['ideal_excitations'],semiconductor_access_policy=net.provenance['terminal_access_policy'],
            partition='PEX metal/intermetal vias only; ideal equipotential diffusion-contact access; official PSP geometry unmodified',
            uncertainty='Contact/diffusion de-embedding and shared-junction parasitics uncalibrated; no silicon validation',
            deck_sha256=sha256(out/'coupled.cir'),pdk_commit=meta['commit'],terminal_ron_ohm=None)
        (out/'preparation.json').write_text(json.dumps(record,indent=2),encoding='utf8');return record

    def evaluate_operating_point(self,request,raw,*,relative_tolerance=1e-6):
        if not all(math.isfinite(v) for v in raw.values()):raise ValueError('Nonfinite multifinger operating point')
        net=request.network;voltage={n:raw[f'v(n{n})'] for n in net.nodes};residual={n:0. for n in net.nodes};pex=0.;fingers=[]
        for (a,b),g in net.edges.items():
            delta=voltage[a]-voltage[b];residual[a]+=g*delta;residual[b]-=g*delta;pex+=g*delta*delta
        records={r['device_id']:r for r in net.provenance['lvs_terminal_geometry']};mos=0.;drain_component=component(net,net.drain)
        for i,d in enumerate(request.devices):
            local={t:voltage[d.terminals[t][0]] for t in ('D','G','S','B')};curr={t:raw[f'i(vsense_f{i}_{t.lower()})'] for t in local}
            for t,value in curr.items():residual[d.terminals[t][0]]+=value
            power=sum(local[t]*curr[t] for t in local);mos+=power;vds=local['D']-local['S']
            fingers.append(dict(device_id=d.device_id,model=d.model_key,width_um=d.width_um,length_um=d.length_um,terminal_nodes=d.terminals,
                position_um=records[d.device_id]['position_um'],currents_a=curr,local_voltages_v=local,vgs_v=local['G']-local['S'],
                vds_v=vds,vbs_v=local['B']-local['S'],power_w=power,effective_secant_ohm=vds/curr['D'] if abs(curr['D'])>1e-15 else None,
                current_closure_a=sum(curr.values()),geometry_parameters=d.geometry_parameters))
            fingers[-1]['external_drain_contribution_a']=sum(current for t,current in curr.items() if d.terminals[t][0] in drain_component)
        supplies={};external=0.
        for n,bias in request.terminal_biases_v.items():
            if abs(voltage[n]-bias)>1e-8:raise ArithmeticError('Bias mismatch')
            current=raw[f'i(vbias{n})'];residual[n]+=current;supplies[n]=-current;external-=bias*current
        scale=max([abs(x) for x in supplies.values()]+[abs(x['currents_a']['D']) for x in fingers]+[1e-30]);absolute=max(abs(x) for x in residual.values())
        for finger in fingers:
            local_scale=max(abs(i) for i in finger['currents_a'].values())
            if abs(finger['current_closure_a'])>max(2e-12,relative_tolerance*local_scale):raise ArithmeticError('Individual finger current conservation failed')
        error=abs(pex+mos-external);power_scale=max(abs(external),abs(pex)+abs(mos),1e-30)
        if absolute>max(2e-12,relative_tolerance*scale) or error>max(2e-13,relative_tolerance*power_scale):raise ArithmeticError('Multifinger KCL/power balance failed')
        current=supplies[net.drain];vds=voltage[net.drain]-voltage[net.source]
        return dict(status='DC_BALANCE_CHECKED',fingers=fingers,terminal_current_a=current,
            terminal_secant_resistance_ohm=vds/current if abs(current)>1e-15 else None,terminal_ron_ohm=None,intrinsic_transistor_ron_ohm=None,
            passive_power_w=pex,device_power_w=mos,external_power_w=external,kcl_relative_error=absolute/scale,kcl_absolute_error_a=absolute,
            power_relative_error=error/power_scale,power_absolute_error_w=error,
            leakage_resolution_a=2e-12,classification='executed_multifinger_psp_not_independent_model_or_silicon_validation')

    def solve_dc(self,request,output_dir,*,external_ports,timeout_seconds=180):
        self._validate(request,external_ports)
        if request.network.source==request.network.drain:
            return dict(status='SHORT',spice_executed=False,terminal_current_a=None,terminal_ron_ohm=None,terminal_secant_resistance_ohm=0.,fingers=[],scope='Ideal external contacts share one physical boundary node')
        if external_access_is_open(request):
            prepared=self.prepare(request,output_dir,external_ports=external_ports)
            result=dict(status='OPEN',prepared=prepared,spice_executed=False,terminal_current_a=0.,terminal_secant_resistance_ohm=None,
                terminal_ron_ohm=None,fingers=[],scope='Physical external Source/Drain has no conductive path to a recognized semiconductor terminal; no finite R_ON forced')
            (Path(output_dir)/'coupled_result.json').write_text(json.dumps(result,indent=2));return result
        result=super().solve_dc(request,output_dir,external_ports=external_ports,timeout_seconds=timeout_seconds)
        off_bias=all(f['local_voltages_v']['G']-min(f['local_voltages_v']['D'],f['local_voltages_v']['S'])<=1e-8 for f in result['fingers'])
        result.update(status='OFF_LEAKAGE' if off_bias else 'EXECUTED_MULTIFINGER_UNVALIDATED',
            channel_off_bias_condition=off_bias,
            low_external_current=abs(result['terminal_current_a'])<1e-9,
            semiconductor_partition_audit=request.network.provenance.get('semiconductor_partition_audit'),
            classification='executed_multifinger_PSP_with_physical_PEX_no_independent_model_or_silicon_validation',
            ideal_excitations=request.network.provenance['ideal_excitations'],
            spice_executed=True,temperature_c=request.temperature_c,external_off_classification_threshold_a=1e-9,
            interpretation='OFF denotes nonpositive gate-to-lowest-D/S bias for enhancement LV NMOS, not topological OPEN. Low current alone is not proof of OFF; leakage below numerical resolution is not quantitatively validated.')
        out=Path(output_dir)
        result['drain_component_finger_current_sum_a']=sum(f['external_drain_contribution_a'] for f in result['fingers'])
        result['external_vs_fingers_current_delta_a']=result['terminal_current_a']-result['drain_component_finger_current_sum_a']
        if request.network.drain in component(request.network,request.network.source):
            result['status']='METALLIC_BYPASS';result['interpretation']='Physical finite-resistance metal route exists between external terminals; not a MOS-only R_ON'
        from .ngspice_backend import read_ascii_operating_point
        from ..reporting.bus_fields import write_bus_fields
        fields=write_bus_fields(request.network,read_ascii_operating_point(out/'operating_point.raw'),out)
        if abs(fields['integrated_pex_power_w']-result['passive_power_w'])>max(1e-15,1e-6*abs(result['passive_power_w'])):raise ArithmeticError('Independent triangle/via energy does not match graph power')
        result['physical_bus_summary']=fields
        with (out/'finger_currents.csv').open('w',newline='',encoding='utf8') as f:
            writer=csv.DictWriter(f,fieldnames=['device_id','id_a','vgs_v','vds_v','vbs_v','power_w','effective_secant_ohm']);writer.writeheader()
            for row in result['fingers']:writer.writerow(dict(device_id=row['device_id'],id_a=row['currents_a']['D'],**{k:row[k] for k in ('vgs_v','vds_v','vbs_v','power_w','effective_secant_ohm')}))
        result['output_sha256']={p.name:sha256(p) for p in out.iterdir() if p.is_file() and p.name!='coupled_result.json'}
        (out/'coupled_result.json').write_text(json.dumps(result,indent=2),encoding='utf8');return result
