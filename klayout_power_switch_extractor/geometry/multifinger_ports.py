"""Exact terminal regions from the official LVS, with real Contact/Metal1 landings."""
from pathlib import Path
import json
from .mesh import pya as db,extract_polygon_coordinates
from .terminal_ports import prop
from .ihp_lvs import sha256,verify_pdk


def terminal_geometry(recognition_path,database_path,pdk_root):
    record=json.loads(Path(recognition_path).read_text(encoding='utf8'));metadata=verify_pdk(pdk_root)
    if record['pdk_commit']!=metadata['commit'] or record['pdk_manifest_sha256']!=sha256(Path(pdk_root)/'manifest.json'):
        raise ValueError('LVS/PDK provenance changed')
    if sha256(database_path)!=record['lvs_database_sha256']:raise ValueError('LVS database changed')
    database=db.LayoutVsSchematic();database.read(str(database_path));dbu=float(prop(prop(database,'internal_layout'),'dbu'))
    metal=database.layer_by_name(record['probe_layers']['8/0']);contact=database.layer_by_name(record['probe_layers']['6/0'])
    devices={r['device_id']:r for r in record['devices']};result=[]
    def patches(region):
        return tuple((tuple(o),tuple(tuple(h) for h in holes)) for o,holes in (extract_polygon_coordinates(p,dbu) for p in region.each()))
    for circuit in database.netlist().each_circuit():
        for device in circuit.each_device():
            identity=f'{prop(circuit,"name")}:{prop(device,"id")}'
            if identity not in devices:continue
            entry=dict(devices[identity]);entry['terminal_geometry']={};trans=prop(device,'trans')
            entry['position_um']=[float(trans.disp.x),float(trans.disp.y)]
            for terminal in ('D','G','S','B'):
                tid=prop(device,'device_class').terminal_id(terminal);net=device.net_for_terminal(tid)
                ref=next(r for r in net.each_terminal() if prop(prop(r,'device'),'id')==prop(device,'id') and prop(r,'terminal_id')==tid)
                regions=database.shapes_of_terminal(ref);region=db.Region()
                for piece in regions.values():region|=piece
                region.merge();landings=contact&region
                if terminal in ('D','S'):
                    if landings.is_empty():raise ValueError('No physical diffusion contact for '+identity+':'+terminal)
                    if not (landings-metal).is_empty():raise ValueError('Device contact is not fully landed on Metal1')
                    for polygon in landings.each():
                        found=database.probe_net(metal,polygon.bbox().center().to_dtype(dbu))
                        if found is None or prop(found,'cluster_id')!=entry['terminals'][terminal]['cluster_id']:
                            raise ValueError('Contact/Metal1 and official diffusion net disagree')
                entry['terminal_geometry'][terminal]=dict(semiconductor_regions=patches(region),contact_patches=patches(landings),
                    physical_semiconductor_area_um2=region.area()*dbu*dbu,physical_semiconductor_perimeter_um=region.perimeter()*dbu,
                    connection='physical_diffusion_Contact_Metal1' if terminal in ('D','S') else ('no_physical_metal_landing' if landings.is_empty() else 'contact_present_requires_explicit_metal_binding'))
            result.append(entry)
    if len(result)!=len(devices):raise ValueError('Not all LVS devices have terminal geometry')
    return result


def audit_shared_junction_geometry(records):
    groups={}
    for record in records:
        for terminal in ('D','S'):
            g=record['terminal_geometry'][terminal];key=json.dumps(g['contact_patches'],sort_keys=True)
            row=groups.setdefault(key,dict(physical_area_um2=g['physical_semiconductor_area_um2'],physical_perimeter_um=g['physical_semiconductor_perimeter_um'],lvs_area_sum_um2=0.,lvs_perimeter_sum_um=0.,terminals=[]))
            row['lvs_area_sum_um2']+=record['parameters']['AD' if terminal=='D' else 'AS']
            row['lvs_perimeter_sum_um']+=record['parameters']['PD' if terminal=='D' else 'PS'];row['terminals'].append(record['device_id']+':'+terminal)
    rows=list(groups.values());area=max(abs(r['lvs_area_sum_um2']-r['physical_area_um2']) for r in rows);perimeter=max(abs(r['lvs_perimeter_sum_um']-r['physical_perimeter_um']) for r in rows)
    return dict(status='SHARED_JUNCTION_PARTITION_MATCHES_PHYSICAL_REGIONS' if max(area,perimeter)<1e-8 else 'JUNCTION_PARTITION_REQUIRES_REVIEW',
        groups=rows,max_area_delta_um2=area,max_perimeter_delta_um=perimeter,
        scope='Official per-device AS/AD/PS/PD preserved; shared areas/perimeters checked once, not empirical resistance calibration')
