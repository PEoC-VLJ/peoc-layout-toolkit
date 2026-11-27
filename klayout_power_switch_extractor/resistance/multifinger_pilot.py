"""Real-layout multi-instance PSP request with explicitly declared ideal G/B bias.

Contact unions are ideal semiconductor terminal access ports, NOT inferred metal
connections. This selectable model partition does not calibrate diffusion/contact R.
"""
from pathlib import Path
import json,hashlib
from ..geometry.ihp_lvs import IhpLvsRunner,verify_pdk,sha256
from ..geometry.multifinger_ports import terminal_geometry,audit_shared_junction_geometry
from ..geometry.physical_layout import extract_geometry
from ..geometry.contact_footprints import region
from ..geometry.connectivity import get_starter_rules
from .physical_network import Electrode,ElectrodeGroup,build_network,electrical_config_from_profile
from .mos_pex import MosTerminalAssociation,CompactModelBundle,CoupledDCRequest,VerifiedArtifact,network_fingerprint


class IdealTerminalShort(ValueError):
    status='SHORT'


def build_multifinger_pilot(config_path,pdk_root,klayout,output_dir,backend,*,recognition_bundle=None):
    source=Path(config_path).resolve();config=json.loads(source.read_text());base=source.parent;out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
    gds=(base/config['gds']).resolve();profile=json.loads((base/config['technology_profile']).read_text(encoding='utf8'))
    if recognition_bundle is None:recognition=IhpLvsRunner(pdk_root,klayout).recognize(gds,out/'lvs',top_cell=config.get('top_cell'))
    else:
        import shutil
        bundle=Path(recognition_bundle);recognition=json.loads((bundle/'recognition.json').read_text())
        if recognition['gds_sha256']!=sha256(gds):raise ValueError('Cached LVS does not match current GDS')
        (out/'lvs').mkdir();shutil.copyfile(bundle/'recognition.json',out/'lvs/recognition.json');shutil.copyfile(bundle/'layout.lvsdb',out/'lvs/layout.lvsdb')
    records=terminal_geometry(out/'lvs/recognition.json',out/'lvs/layout.lvsdb',pdk_root)
    if len(records)!=config['expected_devices']:raise ValueError('Unexpected LVS device count')
    if config.get('terminal_access_policy')!='ideal_equipotential_contact_union':raise ValueError('Explicit semiconductor Contact access policy required')
    if set(config.get('ideal_excitations',{}))!={'G','B'}:raise ValueError('Missing/floating G/B: declare ideal excitations explicitly or supply a physical binding')
    if any(config['ideal_excitations'][t].get('kind')!='ideal_lvs_net_bias_not_physical_metal' for t in ('G','B')):raise ValueError('G/B ideal bias must not be labelled a physical route')
    electrical=profile.get('electrical_network') or electrical_config_from_profile(profile,get_starter_rules(profile['technology']))
    snap=extract_geometry(gds,electrical['layers'],[r['cut'] for r in electrical.get('bridges',[])],config.get('top_cell'))
    electrodes={}
    for t in ('S','D'):
        d=config['external_contacts'][t]
        definitions=d.get('patches') or [dict(polygon_um=polygon,holes_um=d.get('holes_um',[])) for polygon in d.get('patches_um',[d.get('polygon_um')])]
        patches=tuple((tuple(tuple(p) for p in patch['polygon_um']),tuple(tuple(tuple(p) for p in hole) for hole in patch.get('holes_um',[]))) for patch in definitions)
        electrode=ElectrodeGroup(d['layer'],patches,t)
        metal=None
        for domain in snap.domains:
            if domain.layer==electrode.layer:metal=region(domain.outer,domain.holes) if metal is None else metal|region(domain.outer,domain.holes)
        if metal is None or any(not (region(poly,holes)-metal).is_empty() for poly,holes in patches):raise ValueError('External footprint not fully inside actual metal')
        electrodes[t]=electrode
    groups={};names={}
    for i,record in enumerate(records):
        for t in ('D','S'):
            name=f'access_{i}_{t}';names[(record['device_id'],t)]=name
            groups[name]=ElectrodeGroup('8/0',record['terminal_geometry'][t]['contact_patches'],name)
    network=build_network(snap,electrical,electrodes['S'],electrodes['D'],config['mesh_target_um'],extra_electrodes=groups)
    if network.source==network.drain and config['bias_v']['S']!=config['bias_v']['D']:
        raise IdealTerminalShort('SHORT: Source/Drain footprints share one ideal boundary node; different prescribed voltages are incompatible, no current inferred')
    virtual={};next_node=max(network.nodes)+1;biases={network.source:float(config['bias_v']['S']),network.drain:float(config['bias_v']['D'])}
    for record in records:
        for t in ('G','B'):
            key=(record['circuit'],record['terminals'][t]['cluster_id'])
            voltage=float(config['ideal_excitations'][t]['voltage_v'])
            if key not in virtual:
                virtual[key]=next_node;network.nodes.add(next_node);network.node_locations[next_node]=[];next_node+=1
            node=virtual[key]
            if node in biases and biases[node]!=voltage:raise ValueError('Conflicting excitation of shared LVS net')
            biases[node]=voltage
    audit=audit_shared_junction_geometry(records)
    network.provenance.update(lvs_record=recognition,lvs_terminal_geometry=records,ideal_excitations=config['ideal_excitations'],semiconductor_partition_audit=audit,
        terminal_access_policy=config['terminal_access_policy'],quantity='multifinger PSP/PEX with explicit ideal semiconductor landings; not silicon-validated')
    network.provenance['bound_device_nodes']={r['device_id']:{**{t:(network.external_ports[names[(r['device_id'],t)]],) for t in ('D','S')},
        **{t:(virtual[(r['circuit'],r['terminals'][t]['cluster_id'])],) for t in ('G','B')}} for r in records}
    fingerprint=network_fingerprint(network);rule=Path(pdk_root)/'lvs/rule_decks/mos_extraction.lvs';devices=[]
    for record in records:
        terminals=network.provenance['bound_device_nodes'][record['device_id']]
        devices.append(MosTerminalAssociation(record['device_id'],record['model_key'],record['width_um'],record['length_um'],terminals,
            snap.provenance['geometry_sha256'],VerifiedArtifact(str(rule),sha256(rule)),record['device_id'],fingerprint,recognition['lvs_database_sha256'],dict(record['parameters'])))
    metadata=verify_pdk(pdk_root)
    bundle=CompactModelBundle(metadata['commit'],config['corner'],('sg13_lv_nmos',),tuple(VerifiedArtifact(str(Path(pdk_root)/n),r['sha256']) for n,r in metadata['files'].items()),'ngspice',backend.expected_version)
    request=CoupledDCRequest(network,tuple(devices),bundle,biases,config['temperature_c']);request.validate()
    (out/'association.json').write_text(json.dumps(dict(records=records,node_terminals={d.device_id:d.terminals for d in devices},ideal_excitations=config['ideal_excitations'],
        network_sha256=fingerprint,gds_sha256=sha256(gds),semiconductor_partition_audit=audit,partition='semiconductor contacts ideal equipotential unions; no added diffusion/Contact resistance'),indent=2),encoding='utf8')
    return request,{'S':network.source,'D':network.drain},recognition
