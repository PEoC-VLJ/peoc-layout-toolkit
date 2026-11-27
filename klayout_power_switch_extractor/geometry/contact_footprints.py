"""External boundary contacts in top-cell micrometres; never GDS geometry."""
from dataclasses import dataclass
import math
from .mesh import pya as db, extract_polygon_coordinates

QUANTUM_UM = 1e-5  # 0.01 nm Boolean grid; source contours remain unchanged.


def region(outer, holes=()):
    if len(outer)<3 or not all(math.isfinite(v) for p in outer for v in p):
        raise ValueError('Contact requires at least three finite vertices')
    def point(x,y):
        coords=(round(x/QUANTUM_UM),round(y/QUANTUM_UM))
        if max(abs(c) for c in coords)>2147483647:
            raise ValueError('Boolean footprint coordinates exceed native 32-bit range (+/-21474 um); translate layout explicitly')
        return db.Point(*coords)
    poly=db.Polygon([point(x,y) for x,y in outer])
    for hole in holes:
        poly.insert_hole([point(x,y) for x,y in hole])
    result=db.Region(poly)
    if result.area()<=0: raise ValueError('Zero-area footprint')
    return result


def intersections(outer, holes, domain):
    clipped=region(outer,holes) & region(domain.outer,domain.holes)
    return tuple((tuple(o),tuple(tuple(h) for h in hs)) for o,hs in
                 (extract_polygon_coordinates(p,QUANTUM_UM) for p in clipped.each()))


@dataclass(frozen=True)
class ContactFootprint:
    terminal: str
    polygon: tuple
    holes: tuple = ()
    label: str = ''
    source_ruler_id: int | None = None

    @classmethod
    def rectangle(cls,terminal,x,y,width,height,label=''):
        if not all(math.isfinite(v) for v in (x,y,width,height)) or width<=0 or height<=0:
            raise ValueError('Contact rectangle requires finite coordinates and positive dimensions')
        return cls(terminal,((x,y),(x+width,y),(x+width,y+height),(x,y+height)),label=label)

    def validate(self, port, dbu):
        if self.terminal != port.terminal: raise ValueError('Contact terminal mismatch')
        metal=db.Region()
        for poly in port.polygons:
            outer,holes=extract_polygon_coordinates(poly,dbu)
            metal |= region(outer,holes)
        patch=region(self.polygon,self.holes)
        if not (patch-metal).is_empty():
            raise ValueError('Contact footprint must lie entirely within selected metal, outside holes')
        return self
