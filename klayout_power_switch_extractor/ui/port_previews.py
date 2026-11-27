"""Two lightweight Qt views of the *captured* D and S electrode polygons.

The geometry displayed is a selection snapshot in layout XY coordinates, not a
conductivity simulation. The same scene coordinate scale is used for both views.
"""
from __future__ import annotations
from typing import Any
from klayout_power_switch_extractor.geometry.terminal_ports import prop


def combined_extent(ports: dict) -> tuple[float, float, float, float]:
    boxes = [box for port in ports.values() for box in port.boxes_um]
    if not boxes:
        return (0., 0., 100., 100.)
    l=min(b[0] for b in boxes); bot=min(b[1] for b in boxes)
    r=max(b[2] for b in boxes); t=max(b[3] for b in boxes)
    margin=max(r-l,t-bot,0.01)*0.12
    return (l-margin,bot-margin,r+margin,t+margin)


def polygon_contours_um(poly: Any, dbu: float) -> list[list[tuple[float,float]]]:
    """Return exact hull and holes of a captured integer-DBU polygon."""
    hull=[(float(prop(pt,'x'))*dbu,float(prop(pt,'y'))*dbu)
          for pt in poly.each_point_hull()]
    contours=[hull] if len(hull)>=3 else []
    for idx in range(int(prop(poly,'holes',0))):
        pts=[(float(prop(pt,'x'))*dbu,float(prop(pt,'y'))*dbu)
             for pt in poly.each_point_hole(idx)]
        if len(pts)>=3:
            contours.append(pts)
    return contours


def draw_port_previews(pya: Any, views: dict, scenes: dict, ports: dict, dbu: float, contacts=None):
    warnings=[]
    l,b,r,t=combined_extent(ports)
    w,h=max(r-l,1e-3),max(t-b,1e-3)
    for terminal in ('D','S'):
        scene=scenes[terminal]
        scene.clear()
        active=ports.get(terminal)
        other=ports.get('S' if terminal=='D' else 'D')
        if not active:
            scene.addText(f'{terminal}: select polygons in KLayout, then Capture {terminal}')
            rect=pya.QRectF(0,0,380,210)
            try:
                scene.setSceneRect(rect)
            except AttributeError:
                scene.sceneRect=rect
            continue
        # Top-down view with Y pointing upward (Qt scene Y points down).
        for which,port in [('context',other),('selected',active)]:
            if port is None:
                continue
            foreground=(which=='selected')
            fill=pya.QColor('#c35c9d' if terminal=='D' else '#387eb4') if foreground else pya.QColor('#b6bcc4')
            pen=pya.QPen(pya.QColor('#80335f' if terminal=='D' else '#20547b') if foreground else pya.QColor('#8f959a'))
            for poly in port.polygons:
                try:
                    contours=polygon_contours_um(poly,dbu)
                    qcontours=[]
                    for ci,vertices in enumerate(contours):
                        qpoly=pya.QPolygonF()
                        for x,y in vertices:
                            point=pya.QPointF(x,-y)
                            # KLayout's Qt binding uses push_back, not PyQt's append.
                            if hasattr(qpoly,'push_back'):
                                qpoly.push_back(point)
                            else:
                                qpoly.append(point)
                        qcontours.append(qpoly)
                    if len(qcontours)>1 and hasattr(pya,'QPainterPath') and hasattr(scene,'addPath'):
                        path=pya.QPainterPath()
                        for polygon in qcontours:
                            path.addPolygon(polygon)
                            if hasattr(path, 'closeSubpath'):
                                path.closeSubpath()
                        if hasattr(path,'setFillRule'):
                            path.setFillRule(pya.Qt.OddEvenFill)
                        else:
                            path.fillRule=pya.Qt.OddEvenFill
                        scene.addPath(path,pen,pya.QBrush(fill))
                    else:
                        for polygon in qcontours:
                            brush=pya.QBrush(fill if len(qcontours)==1 else pya.QColor('transparent'))
                            scene.addPolygon(polygon,pen,brush)
                        if len(qcontours)>1:
                            warnings.append('Holes shown as exact unfilled contours; compound Qt fill unavailable.')
                except (AttributeError,TypeError):
                    # Never replace a selected polygon by an unlabeled rectangle.
                    scene.addText('Exact polygon preview unavailable for this Qt binding; geometry is unchanged.')
                    warnings.append('Exact polygon preview unavailable; no bounding-box substitution.')
        for patch in (contacts or {}).get(terminal,()):
            for ring in (patch.polygon,)+patch.holes:
                polygon=pya.QPolygonF()
                for x,y in ring:
                    pt=pya.QPointF(x,-y)
                    if hasattr(polygon,'push_back'): polygon.push_back(pt)
                    else: polygon.append(pt)
                scene.addPolygon(polygon,pya.QPen(pya.QColor('#ffb000')),pya.QBrush(pya.QColor('transparent')))
        if contacts:
            scene.addText(f'{terminal}: {len(contacts.get(terminal,()))} local voltage contact(s), yellow')
        rect=pya.QRectF(l,-t,w,h)
        try:
            scene.setSceneRect(rect)
        except AttributeError:
            scene.sceneRect=rect
        try:
            views[terminal].fitInView(rect,pya.Qt.KeepAspectRatio)
        except (AttributeError,TypeError):
            pass
    return sorted(set(warnings))
