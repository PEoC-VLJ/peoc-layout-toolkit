"""Immutable geometry snapshots in um, independent of electrical discretization."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
from .mesh import extract_polygon_coordinates
from .layout_loader import LayoutLoader


@dataclass(frozen=True)
class PolygonDomain:
    layer: str
    polygon_id: str
    outer: tuple
    holes: tuple


@dataclass(frozen=True)
class GeometrySnapshot:
    domains: tuple
    cuts: tuple
    provenance: dict


def extract_geometry(layout_input, layer_ids, cut_ids=(), cell_name=None):
    loader=layout_input if isinstance(layout_input,LayoutLoader) else LayoutLoader(layout_input)
    cell=loader.get_cell(cell_name)
    domains=[];cuts=[]
    for ids,output,merge in ((layer_ids,domains,True),(cut_ids,cuts,False)):
        for lid in sorted(set(ids)):
            layer,dt=map(int,lid.split('/'))
            region=loader.get_region(cell,layer,dt)
            if merge: region=region.merged()
            for index,poly in enumerate(region.each()):
                outer,holes=extract_polygon_coordinates(poly,loader.dbu)
                output.append(PolygonDomain(lid,f'{lid}:{index}',tuple(outer),tuple(tuple(h) for h in holes)))
    content=json.dumps([d.__dict__ for d in domains+cuts],sort_keys=True).encode()
    file=loader.file_path
    return GeometrySnapshot(tuple(domains),tuple(cuts),dict(
        source='GDS' if file else 'KLayout_database',cell=cell.name,dbu_um=loader.dbu,
        gds_path=str(file) if file else None,
        gds_sha256=hashlib.sha256(Path(file).read_bytes()).hexdigest() if file else None,
        geometry_sha256=hashlib.sha256(content).hexdigest(),units='um',
        warnings=['File hash identifies disk bytes; geometry hash identifies the active extracted geometry.']))
