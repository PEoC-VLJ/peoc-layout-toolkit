"""Reproducible configured single-NMOS pilot; no material/model fallback."""
from pathlib import Path
import json
import math
from ..geometry.ihp_lvs import IhpLvsRunner,verify_pdk
from ..geometry.physical_layout import extract_geometry
from ..geometry.contact_footprints import region
from ..geometry.mesh import point_in_polygon_with_holes
from .physical_network import Electrode,build_network,electrical_config_from_profile
from ..geometry.connectivity import get_starter_rules
from .lvs_binding import bind_single_mos
from .mos_pex import VerifiedArtifact,CompactModelBundle,CoupledDCRequest
from .ngspice_backend import NgspicePspBackend


def build_configured_pilot(config_path,pdk_root,klayout,output_dir,*,backend=None):
    config_path=Path(config_path).resolve();config=json.loads(config_path.read_text(encoding='utf8'))
    base=config_path.parent;gds=(base/config['gds']).resolve();profile_path=(base/config['technology_profile']).resolve()
    profile=json.loads(profile_path.read_text(encoding='utf8'));out=Path(output_dir).resolve();out.mkdir(parents=True,exist_ok=False)
    recognition=IhpLvsRunner(pdk_root,klayout).recognize(gds,out/'lvs',top_cell=config.get('top_cell'))
    if len(recognition['devices'])!=1:raise NotImplementedError('A circuit containing exactly one recognized NMOS is required for the first pilot')
    electrical=profile.get('electrical_network') or electrical_config_from_profile(profile,get_starter_rules(profile['technology']))
    snap=extract_geometry(gds,electrical['layers'],[r['cut'] for r in electrical.get('bridges',[])],config.get('top_cell'))
    electrodes={}
    for terminal in ('S','D','G','B'):
        definition=config['external_contacts'][terminal]
        electrode=Electrode(definition['layer'],tuple(tuple(p) for p in definition['polygon_um']),terminal,
                            tuple(tuple(tuple(p) for p in h) for h in definition.get('holes_um',[])))
        metal=None
        for domain in snap.domains:
            if domain.layer==electrode.layer:
                piece=region(domain.outer,domain.holes);metal=piece if metal is None else metal|piece
        if metal is None or not (region(electrode.polygon,electrode.holes)-metal).is_empty():
            raise ValueError('External contact must be entirely within actual configured metal: '+terminal)
        electrodes[terminal]=electrode
    # Finite intrinsic landing patches avoid a mesh-dependent point-contact
    # singularity. No Contact/diffusion resistance is added to the PSP partition.
    contacts=extract_geometry(gds,['6/0'],cell_name=config.get('top_cell'))
    contact_region=None
    for domain in contacts.domains:
        piece=region(domain.outer,domain.holes)
        contact_region=piece if contact_region is None else contact_region|piece
    internal={}
    for terminal in ('S','D','G','B'):
        definition=config['intrinsic_contact_landings'][terminal]
        landing=Electrode(definition['layer'],tuple(tuple(p) for p in definition['polygon_um']),'intrinsic_'+terminal)
        if landing.layer!='8/0' or contact_region is None or not (region(landing.polygon)-contact_region).is_empty():
            raise ValueError('Complete intrinsic landing must lie in actual Contact 6/0 and first metal: '+terminal)
        metal=None
        for domain in snap.domains:
            if domain.layer==landing.layer:
                piece=region(domain.outer,domain.holes);metal=piece if metal is None else metal|piece
        if metal is None or not (region(landing.polygon)-metal).is_empty():raise ValueError('Intrinsic landing outside actual metal')
        internal['intrinsic_'+terminal]=landing
    network=build_network(snap,electrical,electrodes['S'],electrodes['D'],config['mesh_target_um'],
        extra_electrodes={**{k:electrodes[k] for k in ('G','B')},**internal})
    anchors={}
    for terminal in ('S','D','G','B'):
        definition=config['intrinsic_contact_landings'][terminal];polygon=definition['polygon_um']
        x=sum(p[0] for p in polygon)/len(polygon);y=sum(p[1] for p in polygon)/len(polygon)
        candidates=[(math.hypot(p['x_um']-x,p['y_um']-y),node,p) for node,points in network.node_locations.items() for p in points
                    if p['layer']==definition['layer'] and point_in_polygon_with_holes(p['x_um'],p['y_um'],polygon,definition.get('holes_um',[]))]
        if not candidates:raise ValueError('Intrinsic contact landing has no mesh node; refine explicitly: '+terminal)
        _,node,point=min(candidates,key=lambda row:(row[0],row[1]))
        anchors[terminal]=dict(node=node,layer_id=definition['layer'],layer_name=recognition['probe_layers'][definition['layer']],
                               x_um=point['x_um'],y_um=point['y_um'])
    device=bind_single_mos(network,out/'lvs/recognition.json',out/'lvs/layout.lvsdb',recognition['devices'][0]['device_id'],anchors,pdk_root)
    ports={t:network.external_ports[t] for t in ('S','D','G','B')};biases={}
    for terminal,node in ports.items():
        value=float(config['bias_v'][terminal])
        if node in biases and value!=biases[node]:raise ValueError('Conflicting voltages on one ideal external port')
        biases[node]=value
    metadata=verify_pdk(pdk_root);backend=backend or NgspicePspBackend(pdk_root)
    bundle=CompactModelBundle(metadata['commit'],config['corner'],('sg13_lv_nmos',),
        tuple(VerifiedArtifact(str(Path(pdk_root)/name),r['sha256']) for name,r in metadata['files'].items()),
        'ngspice',backend.expected_version or 'UNAVAILABLE_NOT_EXECUTED')
    request=CoupledDCRequest(network,(device,),bundle,biases,config['temperature_c'])
    return request,ports,recognition,anchors


def prepare_configured_pilot(config_path,pdk_root,klayout,output_dir,*,backend=None,execute=False):
    backend=backend or NgspicePspBackend(pdk_root)
    request,ports,recognition,anchors=build_configured_pilot(config_path,pdk_root,klayout,output_dir,backend=backend)
    out=Path(output_dir).resolve()
    if execute:result=backend.solve_dc(request,out/'dc',external_ports=ports)
    else:result=backend.prepare(request,out/'deck',external_ports=ports)
    result.update(pilot_scope='constructed single-NMOS integration pilot, not experimental validation',
                  physical_gds_sha256=recognition['gds_sha256'],anchors=anchors)
    (out/'pilot_result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
    return result
