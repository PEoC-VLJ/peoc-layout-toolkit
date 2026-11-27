"""Value snapshots of native rulers: never retain borrowed iterator wrappers."""
from dataclasses import dataclass
from .terminal_ports import prop


@dataclass(frozen=True)
class RulerSnapshot:
    annotation_id: int
    points_um: tuple


def snapshot_rulers(view, selected=False):
    method=getattr(view,'each_annotation_selected' if selected else 'each_annotation',None)
    if method is None: return ()
    # Native iterators can invalidate the previous wrapper on advancement.
    result=[]
    for index,annotation in enumerate(method()):
        identifier=int(prop(annotation,'id',index))
        points=tuple((float(prop(p,'x')),float(prop(p,'y'))) for p in prop(annotation,'points'))
        result.append(RulerSnapshot(identifier,points))
    return tuple(result)


def choose_ruler(view, annotation_id=None):
    if annotation_id is not None:
        matches=[r for r in snapshot_rulers(view) if r.annotation_id==int(annotation_id)]
    else:
        matches=list(snapshot_rulers(view,selected=True))
        if not matches:
            available=snapshot_rulers(view)
            matches=list(available) if len(available)==1 else []
    if len(matches)!=1:
        raise ValueError('Select exactly one native ruler or specify its explicit ruler ID; no last-ruler inference')
    return matches[0]
