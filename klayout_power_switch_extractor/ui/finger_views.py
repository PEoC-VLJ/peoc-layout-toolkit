"""Per-device table and actual Metal2 FEM current map; no numerical model here."""
from pathlib import Path
import json,math


def update_finger_views(dialog,result=None):
    table=getattr(dialog,'finger_table',None);scene=getattr(dialog,'finger_scene',None)
    if table is None or scene is None:return
    pya=dialog._pya_backend();table.setRowCount(0);scene.clear()
    if not result:return
    fingers=result.get('fingers',[]);table.setRowCount(len(fingers))
    for i,row in enumerate(fingers):
        values=[row['device_id'],f"{row['currents_a']['D']*1e6:.6g}",f"{row['vgs_v']:.6g}",f"{row['vds_v']:.6g}",f"{row['power_w']*1e6:.6g}",f"{row['effective_secant_ohm']:.6g}" if row['effective_secant_ohm'] is not None else 'unresolved']
        for j,value in enumerate(values):table.setItem(i,j,pya.QTableWidgetItem(value))
    if not fingers:
        scene.addText(result.get('status','INVALID')+': no simulated finger currents; no spatial values inferred');return
    path=Path(result['output_directory'])/'run/dc/bus_fields.json'
    if not path.is_file():return
    fields=json.loads(path.read_text());metal=[f for f in fields['fields'] if f['layer']=='10/0']
    maximum=max([math.hypot(x,y) for f in metal for x,y in zip(f['sheet_current_x_a_per_um'],f['sheet_current_y_a_per_um'])]+[1e-30])
    def color(fraction):return pya.QColor(round(255*fraction),40,round(255*(1-fraction)))
    for field in metal:
        for i,tri in enumerate(field['triangles']):
            density=math.hypot(field['sheet_current_x_a_per_um'][i],field['sheet_current_y_a_per_um'][i]);c=color(min(1,density/maximum))
            polygon=pya.QPainterPath();xy=[field['nodes_um'][n] for n in tri];polygon.moveTo(xy[0][0]*100,-xy[0][1]*100)
            for x,y in xy[1:]:polygon.lineTo(x*100,-y*100)
            polygon.closeSubpath();scene.addPath(polygon,pya.QPen(c),pya.QBrush(c))
    imax=max(abs(f['currents_a']['D']) for f in fingers)
    for f in fingers:
        x,y=f['position_um'];c=color(abs(f['currents_a']['D'])/imax);pen=pya.QPen(c);pen.setWidth(5)
        scene.addLine((x-f['width_um']/2)*100,-y*100,(x+f['width_um']/2)*100,-y*100,pen)
    caption=scene.addText(f'Metal2 |J|max={maximum:.4g} A/um; fingers |ID|max={imax*1e6:.4g} uA (separate scales, signed ID in table)')
    caption.pos=pya.QPointF(-570,-520)
    from ..geometry.terminal_ports import prop
    dialog.finger_view.fitInView(prop(scene,'sceneRect'),pya.Qt.KeepAspectRatio)
