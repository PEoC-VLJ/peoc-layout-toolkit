"""Identity-preserving preparation only; no equal-current or width aggregation."""
import copy


def prepare_device_inventory(recognition):
    devices=recognition['devices'];ids=[d['device_id'] for d in devices]
    if len(set(ids))!=len(ids):raise ValueError('Duplicate LVS device identity')
    for device in devices:
        if set(device['terminals'])!={'G','D','S','B'}:raise ValueError('Unresolved four-terminal LVS identity')
        if any(t.get('cluster_id') is None for t in device['terminals'].values()):raise ValueError('Unresolved LVS net')
    return dict(status='IDENTITIES_PREPARED_NOT_COUPLED',gds_sha256=recognition['gds_sha256'],
        pdk_commit=recognition['pdk_commit'],devices=copy.deepcopy(devices),device_count=len(devices),
        equal_current_assumed=False,equivalent_width_mos_created=False,
        terminal_ron_ohm=None,required_next_step='Bind each G/D/S/B landing to physical nodes; solve individual PSP instances. Preserve disconnected external Source as OPEN.')
