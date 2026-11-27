"""Bind reviewed physical metal anchors to exact official LVS device net IDs."""
from pathlib import Path
import json
from ..geometry.ihp_lvs import verify_pdk,sha256
from ..geometry.terminal_ports import prop
from ..geometry.mesh import pya as db
from .mos_pex import MosTerminalAssociation,VerifiedArtifact,network_fingerprint


def bind_single_mos(network,recognition_path,lvs_database_path,device_id,anchors,pdk_root):
    """anchors G/S/D/B -> {node, layer_name, x_um, y_um}.

    Coordinates must be actual nodes on the passive mesh AND probe the matching
    terminal net in the official LVS database. No nearest-net or inferred landing
    is substituted. Contact/diffusion resistance partition remains a reviewed
    model assumption: this establishes topology, not silicon calibration.
    """
    metadata=verify_pdk(pdk_root)
    recognition=json.loads(Path(recognition_path).read_text(encoding='utf8'))
    if recognition.get('status')!='RECOGNIZED':raise ValueError('No successful official LVS recognition')
    if recognition['pdk_commit']!=metadata['commit']:raise ValueError('PDK revision mismatch')
    if recognition['pdk_manifest_sha256']!=sha256(Path(pdk_root)/'manifest.json'):raise ValueError('PDK closure changed')
    if recognition['gds_sha256']!=network.provenance.get('gds_sha256'):raise ValueError('LVS/GDS provenance mismatch')
    if sha256(lvs_database_path)!=recognition['lvs_database_sha256']:raise ValueError('LVS database hash mismatch')
    records=[d for d in recognition['devices'] if d['device_id']==device_id]
    if len(records)!=1:raise ValueError('Choose one unambiguous recognized MOS device')
    record=records[0]
    if len([d for d in recognition['devices'] if d['circuit']==record['circuit']])!=1:
        raise NotImplementedError('Single-device pilot cannot silently omit other recognized MOS devices')
    if record['model_key']!='sg13_lv_nmos':raise NotImplementedError('First pilot supports one LV NMOS only')
    if set(anchors)!={'G','D','S','B'}:raise ValueError('Explicit G/S/D/B physical anchors required')
    database=db.LayoutVsSchematic();database.read(str(lvs_database_path));terminals={}
    dbu=float(prop(prop(database,'internal_layout'),'dbu'))
    def contains(region,anchor):
        point=db.Point(round(anchor['x_um']/dbu),round(anchor['y_um']/dbu))
        return any(polygon.inside(point) for polygon in region.each())
    for key,anchor in anchors.items():
        if anchor['layer_id']!=recognition.get('first_metal_layer_id'):
            raise NotImplementedError('First pilot requires intrinsic anchors on actual Metal1/contact landings; higher routing remains in PEX')
        node=int(anchor['node']);locations=network.node_locations.get(node,())
        if not any(p['layer']==anchor['layer_id'] and abs(p['x_um']-anchor['x_um'])<1e-10 and abs(p['y_um']-anchor['y_um'])<1e-10 for p in locations):
            raise ValueError('Anchor is not an actual passive mesh node: '+key)
        if recognition.get('probe_layers',{}).get(anchor['layer_id'])!=anchor['layer_name']:
            raise ValueError('LVS probe layer has no verified physical GDS identity')
        layer=database.layer_by_name(anchor['layer_name'])
        if layer is None:raise ValueError('LVS probe layer unavailable: '+anchor['layer_name'])
        if not contains(layer,anchor):raise ValueError('Anchor is outside the actual LVS metal geometry')
        info=database.layer_info(database.layer_index(anchor['layer_name']))
        if f'{prop(info,"layer")}/{prop(info,"datatype")}'!=anchor['layer_id']:
            raise ValueError('LVS layer metadata does not match passive node layer')
        net=database.probe_net(layer,db.DPoint(anchor['x_um'],anchor['y_um']))
        expected=record['terminals'].get(key)
        if net is None or expected is None or prop(net,'cluster_id')!=expected['cluster_id'] or prop(prop(net,'circuit'),'name')!=record['circuit']:
            raise ValueError('Physical metal anchor does not resolve to official LVS '+key+' net')
        contact=database.layer_by_name(recognition['probe_layers'][recognition['contact_layer_id']])
        if contact is None or not contains(contact,anchor):
            raise ValueError('Intrinsic anchor must lie on a real contact cut connected to LVS '+key)
        contact_net=database.probe_net(contact,db.DPoint(anchor['x_um'],anchor['y_um']))
        if contact_net is None or prop(contact_net,'cluster_id')!=expected['cluster_id']:
            raise ValueError('Intrinsic anchor must lie on a real contact cut connected to LVS '+key)
        terminals[key]=(node,)
    rule=Path(pdk_root)/'lvs/rule_decks/mos_extraction.lvs'
    return MosTerminalAssociation(device_id,record['model_key'],record['width_um'],record['length_um'],terminals,
        network.provenance['geometry_sha256'],VerifiedArtifact(str(rule),sha256(rule)),device_id,
        network_fingerprint(network),recognition['lvs_database_sha256'],record.get('parameters',{}))
