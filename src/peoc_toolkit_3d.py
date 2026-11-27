"""Experimental PDK-aware 3D *geometry* and solved 2D Metal1 overlays.

Shows real 2D masks from current PCell, raster-extruded with educational Z values;
no 3D semiconductor current, carrier transport or thermal simulation is implied.
"""
import math
from klayout.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QComboBox,
    QLabel,QSlider,QGraphicsView,QGraphicsScene,QPushButton,QCheckBox)
from klayout.QtCore import Qt_Orientation, QPointF
from klayout.QtGui import QBrush,QColor,QPen,QPolygonF
from peoc_toolkit_3d_math import project_point
from peoc_toolkit_3d_geometry import extract_cell_stack, projected_field_lookup, exposed_tile_edges
from peoc_toolkit_resistance_ui import _gradient_color
from peoc_toolkit_qtcompat import qt_get, qt_str, qt_int, qt_float, qt_bool


def _val(prop):
    return prop() if callable(prop) else prop


class RotateZoomView(QGraphicsView):
    """Mouse drag rotates, wheel zooms; works with KLayout assignable Qt signals."""
    def __init__(self,scene,viewer):
        super().__init__(scene,viewer.dialog)
        self.viewer=viewer
        self.anchor=None

    def mousePressEvent(self,event):
        try:
            pos=_val(event.pos)
            self.anchor=(float(_val(pos.x)),float(_val(pos.y)))
        except Exception:self.anchor=None
        try:super().mousePressEvent(event)
        except Exception:pass

    def mouseMoveEvent(self,event):
        if self.anchor is not None:
            try:
                pos=_val(event.pos)
                x,y=float(_val(pos.x)),float(_val(pos.y))
                dx,dy=x-self.anchor[0],y-self.anchor[1]
                self.anchor=(x,y)
                self.viewer.yaw.setValue((int(self.viewer.yaw.value)+int(dx*.65))%361)
                self.viewer.elevation.setValue(max(5,min(85,int(self.viewer.elevation.value)-int(dy*.45))))
                return
            except Exception:pass
        try:super().mouseMoveEvent(event)
        except Exception:pass

    def mouseReleaseEvent(self,event):
        self.anchor=None
        try:super().mouseReleaseEvent(event)
        except Exception:pass

    def wheelEvent(self,event):
        try:
            angle=_val(event.angleDelta)
            d=float(_val(angle.y))
        except Exception:
            try:d=float(_val(event.delta))
            except Exception:d=0
        factor=1.15 if d>0 else (1/1.15)
        try:self.scale(factor,factor)
        except Exception:pass


class Field3DViewer:
    def __init__(self):
        self.dialog=QDialog()
        self.dialog.setWindowTitle('PEoC · PDK layer geometry + 2D field overlay (experimental)')
        self.dialog.resize(960,690)
        self.result=None;self.stack=None;self._reset_zoom=True
        root=QVBoxLayout(self.dialog)
        self.note=QLabel('Actual PCell masks are shown at illustrative technology-profile Z heights. '
                         'Only Metal1 J/V/E is computed; other layers show GEOMETRY, not 3D fields.')
        self.note.setWordWrap(True);root.addWidget(self.note)
        controls=QHBoxLayout()
        self.field=QComboBox();self.field.addItems(['Materials','Metal1 |J|','Metal1 voltage V','Metal1 |E|'])
        controls.addWidget(self.field)
        controls.addWidget(QLabel('Azimuth'))
        self.yaw=QSlider(Qt_Orientation.Horizontal);self.yaw.setRange(0,360);self.yaw.setValue(40)
        controls.addWidget(self.yaw)
        controls.addWidget(QLabel('Elevation'))
        self.elevation=QSlider(Qt_Orientation.Horizontal);self.elevation.setRange(5,85);self.elevation.setValue(32)
        controls.addWidget(self.elevation)
        controls.addWidget(QLabel('Z scale'))
        self.z_magnification=QComboBox()
        for entry in ('0.5x','1x (physical proportions)','1.5x','2x'):
            self.z_magnification.addItem(entry)
        self.z_magnification.setCurrentIndex(1)
        controls.addWidget(self.z_magnification)
        root.addLayout(controls)
        controls2=QHBoxLayout()
        self.show_substrate=QCheckBox('Wells / implants');self.show_substrate.setChecked(True)
        controls2.addWidget(self.show_substrate)
        self.zoom_in=QPushButton('Zoom +');self.zoom_out=QPushButton('Zoom −')
        self.fit=QPushButton('Fit');
        for b in (self.zoom_in,self.zoom_out,self.fit):controls2.addWidget(b)
        root.addLayout(controls2)
        self.scene=QGraphicsScene(self.dialog)
        self.view=RotateZoomView(self.scene,self)
        root.addWidget(self.view)
        self.footer=QLabel('Drag anywhere to rotate · mouse wheel to zoom · materials are not a calibrated cross-section.')
        self.footer.setWordWrap(True);root.addWidget(self.footer)
        self.close=QPushButton('Close');root.addWidget(self.close)
        self.close.clicked=lambda checked:self.dialog.hide()
        self.field.currentIndexChanged=lambda index:self.draw()
        self.yaw.valueChanged=lambda value:self.draw()
        self.elevation.valueChanged=lambda value:self.draw()
        self.show_substrate.toggled=lambda checked:self.draw()
        self.z_magnification.currentIndexChanged=lambda index:self.draw()
        self.zoom_in.clicked=lambda checked:self.view.scale(1.2,1.2)
        self.zoom_out.clicked=lambda checked:self.view.scale(1/1.2,1/1.2)
        self.fit.clicked=lambda checked:self.fit_to_scene()

    def set_result(self,result,layout=None,cell=None,profile=None,db=None):
        self.result=result
        self.stack=None
        if layout is not None and cell is not None and profile is not None and db is not None:
            self.stack=extract_cell_stack(db,layout,cell,profile)
        self._reset_zoom=True
        self.draw()

    def fit_to_scene(self):
        try:self.view.fitInView(self.scene.itemsBoundingRect(),1)
        except Exception:pass

    def _polygon(self,vertices,color):
        pts=QPolygonF([QPointF(float(x),float(y)) for x,y in vertices])
        pen=QPen(color)
        self.scene.addPolygon(pts,pen,QBrush(color))

    def draw(self):
        self.scene.clear()
        if self.stack is None:
            self.footer.setText('No layer-stack geometry. Select a mapped PCell and Inspect/Solve first.')
            return
        stack=self.stack
        yaw=qt_int(self.yaw, 'value', 0)
        elev=qt_int(self.elevation, 'value', 0)
        # Real XY is sampled on a common raster; Z coordinates from technology profile.
        spacing=11.0
        z_idx = qt_int(self.z_magnification, 'currentIndex', 1)
        z_scale_factor=(0.5,1.0,1.5,2.0)[min(max(z_idx, 0), 3)]
        # Preserve common physical units in XY and Z, unlike the old implicit 5x boost.
        zscale=spacing/max(float(stack['step_um']),1e-6)*z_scale_factor
        f_idx = qt_int(self.field, 'currentIndex', 0)
        field=['material','j','v','e'][min(max(f_idx, 0), 3)]
        values=projected_field_lookup(self.result,stack,field) if field!='material' else {}
        vv=[v for v in values.values() if math.isfinite(v)]
        lo=min(vv) if vv else 0.;hi=max(vv) if vv else 1.
        entries=[]
        # Keep polygon edges only on the *external* pixel boundary, never
        # on internal pixel seams (previously produced comb-like walls).
        occupancy={layer['key']:set(layer['cells']) for layer in stack['layers']}
        show_sub = qt_bool(self.show_substrate, 'checked')
        for layer in stack['layers']:
            if not show_sub and layer['kind'] in ('well','implant','active'):continue
            cells=layer['cells'];skip=1  # no missing faces / swiss-cheese decimation
            for i,(x,y) in enumerate(cells):
                if i%skip:continue
                depth=project_point(x*spacing,y*spacing,layer['z1']*zscale,yaw,elev)[2]
                entries.append((depth,layer,x,y))
        entries.sort(key=lambda t:t[0])
        for _,layer,x,y in entries:
            z0=layer['z0']*zscale;z1=layer['z1']*zscale
            x0=x*spacing;y0=y*spacing;x1=x0+spacing;y1=y0+spacing
            colcode=layer['color'].replace('0x','#')
            try:color=QColor(colcode)
            except Exception:color=QColor(130,150,165)
            value=values.get((layer['key'],x,y))
            if field!='material' and value is not None:
                color=_gradient_color((value-lo)/max(hi-lo,1e-25))
            pts=[project_point(xx,yy,z1,yaw,elev)[:2] for xx,yy in ((x0,y0),(x1,y0),(x1,y1),(x0,y1))]
            self._polygon(pts,color)
            # Draw side faces only on the outer boundary of each layer mask.
            # This removes the repeated teeth on every tile from v0.2 preview.
            if layer['kind'] in ('contact','via','metal','poly'):
                for edge in exposed_tile_edges(occupancy[layer['key']],x,y):
                    if edge=='right': xy=((x1,y0),(x1,y1))
                    elif edge=='left': xy=((x0,y1),(x0,y0))
                    elif edge=='top': xy=((x1,y1),(x0,y1))
                    else: xy=((x0,y0),(x1,y0))
                    (xa,ya),(xb,yb)=xy
                    side=[project_point(xx,yy,zz,yaw,elev)[:2]
                          for xx,yy,zz in ((xa,ya,z0),(xb,yb,z0),(xb,yb,z1),(xa,ya,z1))]
                    self._polygon(side,color)
        names=', '.join(s['name'] for s in stack['layers'] if s['cells'])
        self.footer.setText('Cell: {} · {} mask layers · {} raster faces · {}. '\
          'Drag to rotate; wheel to zoom. Sampled mask geometry, educational Z; '
          'field overlays only where Metal1 was SOLVED. Z scale: {}. No 3D carrier/thermal solve.'.format(
              stack['source_cell'],len(stack['layers']),len(entries),names,_val(self.z_magnification.currentText)))
        if self._reset_zoom:
            self.fit_to_scene();self._reset_zoom=False

    def show(self):
        self.dialog.show()
        try:self.dialog.raise_()
        except Exception:pass
