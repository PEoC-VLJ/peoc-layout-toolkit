"""Guided transistor demonstration page. KLayout native D25 is view-only here.

Source/drain roles require user confirmation. The clickable 2D preview
provides an optional picking shortcut, while the pattern selector is a
fallback for KLayout builds with different Qt event handling.
"""
from math import hypot
from klayout.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGroupBox,
    QLabel,QPushButton,QComboBox,QPlainTextEdit,QLineEdit,QSpinBox,QSlider,QCheckBox,
    QGraphicsView,QGraphicsScene,QScrollArea)
from klayout.QtGui import QColor,QPen,QBrush
from klayout.QtCore import Qt_Orientation,QTimer
from peoc_toolkit_resistance import rasterize_klayout
from peoc_toolkit_geometry_audit import audit_layout, format_audit, gf180_solver_ready
from peoc_toolkit_physics import GF180_M1, equivalent_bulk_rho, calibration_metadata
from peoc_toolkit_device import (auto_finger_topology,inspect_mos_pcell,
    effective_finger_resistance,solve_transistor,connected_islands,export_device_result)
from peoc_toolkit_qtcompat import qt_get, qt_str, qt_int, qt_float, qt_bool


class PickableMapView(QGraphicsView):
    def __init__(self,scene,parent):
        super().__init__(scene,parent)
        self.on_pick = None
    def mousePressEvent(self,event):
        try:
            qpos=event.pos
            qpos=qpos() if callable(qpos) else qpos
            pos=self.mapToScene(qpos)
            xp=pos.x() if callable(pos.x) else pos.x
            yp=pos.y() if callable(pos.y) else pos.y
            if self.on_pick:
                self.on_pick(float(xp),float(yp))
        except Exception:
            pass
        try:
            super().mousePressEvent(event)
        except Exception:
            pass


class DeviceUI:
    def __init__(self,parent,controller):
        self.host=controller
        self.tab=QScrollArea(parent)
        self.tab.setWidgetResizable(True)
        self.content=QWidget(self.tab)
        self.tab.setWidget(self.content)
        self.grid=None;self.topology=None;self.analysis=None;self.inspection=None
        self.result=None; self.geometry_audit=None; self.geometry_only=False
        root=QVBoxLayout(self.content)
        self.head=QLabel(self.tab);self.head.setWordWrap(True);root.addWidget(self.head)
        self.step=QLabel(self.tab);self.step.setWordWrap(True);root.addWidget(self.step)
        config=QGroupBox(self.tab);form=QFormLayout(config)
        self.role_label=QLabel(config)
        self.role=QComboBox(config)
        self.role.addItems(['D-S-D / Source in the center','S-D-S / Drain in the center'])
        form.addRow(self.role_label,self.role)
        self.ron_label=QLabel(config);self.ron=QLineEdit('1.0',config)
        form.addRow(self.ron_label,self.ron)
        self.use_pdk_metal=QCheckBox('Use GF180MCU nominal Metal1 Rsq = 90 mΩ/sq (documented)',config)
        self.use_pdk_metal.setChecked(True)
        form.addRow(self.use_pdk_metal)
        self.rho_label=QLabel(config);self.rho=QLineEdit('2.65e-8',config)
        form.addRow(self.rho_label,self.rho)
        self.thickness_label=QLabel(config);self.thickness=QLineEdit('0.54',config)
        form.addRow(self.thickness_label,self.thickness)
        self.vds_label=QLabel(config);self.vds=QLineEdit('0.10',config)
        form.addRow(self.vds_label,self.vds)
        self.vth_label=QLabel(config);self.vth=QLineEdit('0.63',config)
        form.addRow(self.vth_label,self.vth)
        self.vref_label=QLabel(config);self.vref=QLineEdit('3.3',config)
        form.addRow(self.vref_label,self.vref)
        self.mesh_label=QLabel(config);self.mesh=QSpinBox(config)
        self.mesh.setRange(16,55);self.mesh.setValue(35)
        form.addRow(self.mesh_label,self.mesh)
        self.gate_label=QLabel(config);self.gate_box=QWidget(config)
        gate_row=QHBoxLayout(self.gate_box);gate_row.setContentsMargins(0,0,0,0)
        self.gate=QSlider(Qt_Orientation.Horizontal,self.gate_box);self.gate.setRange(0,33);self.gate.setValue(33)
        self.gate_val=QLabel('3.3 V',self.gate_box)
        gate_row.addWidget(self.gate);gate_row.addWidget(self.gate_val)
        form.addRow(self.gate_label,self.gate_box)
        self.unsafe_bias=QCheckBox('Experimental: allow VGS up to 5 V (verify device rating)',config)
        form.addRow(self.unsafe_bias)
        self.corners=QCheckBox('Compare GF180 metal sheet min / typical / max (three solver runs)', config)
        form.addRow(self.corners)
        self.temp_label=QLabel(config);self.temp_box=QWidget(config)
        temp_row=QHBoxLayout(self.temp_box);temp_row.setContentsMargins(0,0,0,0)
        self.temp=QSlider(Qt_Orientation.Horizontal,self.temp_box);self.temp.setRange(20,140);self.temp.setValue(20)
        self.temp_val=QLabel('20 °C',self.temp_box)
        temp_row.addWidget(self.temp);temp_row.addWidget(self.temp_val)
        form.addRow(self.temp_label,self.temp_box)
        root.addWidget(config)
        actions=QHBoxLayout()
        self.inspect=QPushButton(self.tab);self.solve=QPushButton(self.tab)
        self.export=QPushButton(self.tab)
        actions.addWidget(self.inspect);actions.addWidget(self.solve);actions.addWidget(self.export)
        root.addLayout(actions)
        self.open_3d=QPushButton('Experimental 3D J/V viewer',self.tab)
        root.addWidget(self.open_3d)
        self.viewer_3d=None
        self.output=QPlainTextEdit(self.tab);self.output.setReadOnly(True)
        self.output.setMaximumHeight(125);root.addWidget(self.output)
        self.maplabel=QLabel(self.tab);self.maplabel.setWordWrap(True);root.addWidget(self.maplabel)
        self.arrow_direction=QComboBox(self.tab)
        self.arrow_direction.addItems(['Conventional current (I)','Electron drift (electrons)'])
        root.addWidget(self.arrow_direction)
        self.scene=QGraphicsScene(self.tab)
        self.preview=PickableMapView(self.scene,self.tab)
        self.preview.setMinimumHeight(205)
        root.addWidget(self.preview)
        self.pin_legend=QLabel(self.tab)
        self.pin_legend.setWordWrap(True)
        root.addWidget(self.pin_legend)
        self.warning=QLabel(self.tab);self.warning.setWordWrap(True);root.addWidget(self.warning)
        self.inspect.clicked = lambda checked:self.load_layout()
        self.solve.clicked = lambda checked:self.run()
        self.export.clicked = lambda checked:self.export_data()
        self.open_3d.clicked=lambda checked:self.show_3d()
        self.role.currentIndexChanged = lambda index:self.change_role()
        self.use_pdk_metal.toggled=lambda checked:self.toggle_metal_mode()
        self.unsafe_bias.toggled=lambda checked:self.toggle_unsafe_bias()
        self.gate.valueChanged=lambda value:self.change_bias()
        self.temp.valueChanged=lambda value:self.change_bias()
        self._bias_timer=QTimer(self.tab)
        self._bias_timer.setSingleShot(True)
        self._bias_timer.timeout=lambda:self.run()
        self.preview.on_pick=self.pick_island
        self.arrow_direction.currentIndexChanged=lambda index:self.draw()
        self.retranslate()
        self.toggle_metal_mode()

    def toggle_metal_mode(self):
        use_pdk = qt_bool(self.use_pdk_metal, 'checked')
        self.rho.setEnabled(not use_pdk)
        self.rho_label.setEnabled(not use_pdk)

    def toggle_unsafe_bias(self):
        unsafe = qt_bool(self.unsafe_bias, 'checked')
        self.gate.setMaximum(50 if unsafe else 33)
        if not unsafe and qt_float(self.gate, 'value') > 33:
            self.gate.setValue(33)

    def tr(self,key):
        i=self.host.lang
        strings={
            'en':{'head':'Single MOSFET / multi-finger DC prototype — USER-SUPPLIED R_ON + distributed Metal1.',
                  'step':'1. Open any layout and select its technology profile. 2. Inspect geometry and mask roles. 3. If a compatible electrical model is available, confirm D/S, then Solve DC.',
                  'role':'Source / Drain pattern','ron':'R_ON per finger at Vref (Ω)','rho':'Metal1 ρ at 20°C (Ω·m)','thick':'Metal1 thickness (µm)','vds':'Drain–Source voltage (V)','vth':'Assumed threshold Vth (V)','vref':'Gate reference Vref (V)','mesh':'Mesh resolution','gate':'Gate voltage VGS','temp':'Imposed temperature','inspect':'1 · Inspect layout','solve':'2 · Solve / update DC','map':'2D Metal1 J field (conventional-current arrows); click an island to choose the Source pattern.',
                  'warning':'This is a lumped channel + 2D metal model, NOT TCAD. Gate voltage changes an assumed R_ON(VGS), not semiconductor E-field. Temperature is imposed, not calculated. Native 2.5D viewer does not support picking physical faces through this tool.',
                  'export':'Export JSON + CSV','source_center':'Source center · Drain outer islands','drain_center':'Drain center · Source outer islands'},
            'es':{'head':'Prototipo DC de MOSFET con fingers: R_ON introducida + Metal1 distribuido.',
                  'step':'1. Abre cualquier layout y selecciona su perfil tecnológico. 2. Inspecciona geometría y tipos de máscaras. 3. Si existe un modelo eléctrico compatible, confirma D/S y ejecuta Solve DC.',
                  'role':'Distribución Source / Drain','ron':'R_ON por finger a Vref (Ω)','rho':'ρ de Metal1 a 20 °C (Ω·m)','thick':'Espesor de Metal1 (µm)','vds':'Voltaje Drain–Source (V)','vth':'Threshold supuesto Vth (V)','vref':'Gate de referencia Vref (V)','mesh':'Resolución de malla','gate':'Gate voltage VGS','temp':'Temperatura impuesta','inspect':'1 · Inspeccionar layout','solve':'2 · Resolver / actualizar DC','map':'Campo J de Metal1 en 2D (flechas de corriente convencional); pulsa una isla para elegir Source.',
                  'warning':'Modelo de canal concentrado + Metal1 2D, NO TCAD. Gate modifica R_ON(VGS) supuesto, no el E del semiconductor. Temperatura impuesta, no calculada. No es posible seleccionar caras del visor 2.5D nativo mediante esta herramienta.',
                  'export':'Exportar JSON + CSV','source_center':'Source centro · Drain exteriores','drain_center':'Drain centro · Source exteriores'},
            'nl':{'head':'MOSFET DC-prototype met vingers: ingevoerde R_ON + verdeeld Metal1.',
                  'step':'1. Open een layout en kies het technologieprofiel. 2. Inspecteer geometrie en maskertypen. 3. Alleen met een geschikt elektrisch model: bevestig D/S en voer Solve DC uit.',
                  'role':'Source / Drain-patroon','ron':'R_ON per vinger bij Vref (Ω)','rho':'Metal1 ρ bij 20°C (Ω·m)','thick':'Metal1-dikte (µm)','vds':'Drain–Source-spanning (V)','vth':'Aangenomen Vth (V)','vref':'Referentie Gate Vref (V)','mesh':'Roosterresolutie','gate':'Gate-spanning VGS','temp':'Opgelegde temperatuur','inspect':'1 · Inspecteer layout','solve':'2 · Bereken / update DC','map':'2D Metal1 J-veld (conventionele stroompijlen); klik een eiland om Source te kiezen.',
                  'warning':'Geconcentreerd kanaalmodel + 2D metaal, GEEN TCAD. Gate wijzigt aangenomen R_ON(VGS), niet het halfgeleider-E-veld. Temperatuur is opgelegd, niet berekend. Geen selectie van vlakken in native 2.5D.',
                  'export':'Exporteer JSON + CSV','source_center':'Source midden · Drain buiten','drain_center':'Drain midden · Source buiten'}}
        return strings.get(i,strings['en']).get(key,key)

    def retranslate(self):
        self.head.setText(self.tr('head'));self.step.setText(self.tr('step'))
        extra={
          'en':('Use GF180MCU Metal1 Rsq = 90 mΩ/sq (nominal PDK specification)',
                'Experimental VGS override up to 5 V — verify device rating',
                'Compute R_eq for metal Rsq min/typ/max (3 runs)',
                'Experimental 3D field projection (2D solver)'),
          'es':('Usar Metal1 GF180MCU Rsq = 90 mΩ/sq (especificación nominal)',
                'Experimental: permitir VGS hasta 5 V — verificar rating',
                'Comparar R_eq con Rsq metálica min/typ/max (3 simulaciones)',
                'Proyección 3D experimental del campo (solver 2D)'),
          'nl':('Gebruik GF180MCU Metal1 Rsq = 90 mΩ/sq (nominale PDK-waarde)',
                'Experimenteel: VGS tot 5 V — controleer apparaatlimiet',
                'Vergelijk R_eq voor metaal-Rsq min/typ/max (3 berekeningen)',
                'Experimentele 3D-veldprojectie (2D-solver)')}
        a,b,c,d=extra.get(self.host.lang,extra['en'])
        self.use_pdk_metal.setText(a)
        self.unsafe_bias.setText(b)
        self.corners.setText(c)
        self.open_3d.setText(d)
        self.role_label.setText(self.tr('role'))
        self.role.setItemText(0,self.tr('source_center'))
        self.role.setItemText(1,self.tr('drain_center'))
        for label,key in ((self.ron_label,'ron'),(self.rho_label,'rho'),
                          (self.thickness_label,'thick'),(self.vds_label,'vds'),
                          (self.vth_label,'vth'),(self.vref_label,'vref'),
                          (self.mesh_label,'mesh'),(self.gate_label,'gate'),
                          (self.temp_label,'temp')):label.setText(self.tr(key))
        self.inspect.setText(self.tr('inspect'));self.solve.setText(self.tr('solve'))
        self.export.setText(self.tr('export'))
        self.maplabel.setText(self.tr('map'));self.warning.setText(self.tr('warning'))
        if self.host.lang=='es':
            labels=('Corriente convencional (I)','Desplazamiento de electrones')
        elif self.host.lang=='nl':
            labels=('Conventionele stroom (I)','Elektronendrift')
        else:
            labels=('Conventional current (I)','Electron drift (electrons)')
        for i,text in enumerate(labels):self.arrow_direction.setItemText(i,text)
        self._update_stage_hint()

    def load_layout(self):
        """Always audit geometry; only attempt the GF180 educational solver if compatible.

        A valid layout from another PDK is NOT an inspection failure. The
        electrical solver's capability is independent of geometry recognition.
        """
        self.grid=None;self.topology=None;self.inspection=None;self.result=None
        self.geometry_audit=None;self.geometry_only=True
        self.solve.setEnabled(False)
        self.open_3d.setEnabled(False)
        self.scene.clear()
        self.pin_legend.setText('')
        try:
            ctx=self.host.active_context()
            if ctx is None:raise ValueError('Open a layout cell first.')
            layout,cell=ctx
            profile=self.host.selected_profile()
            from peoc_toolkit_technology_guard import assert_technology_match
            from peoc_toolkit_core import discover_layers
            found=discover_layers(layout,cell)
            assert_technology_match(found, profile)
            name=getattr(cell,'name','TOP')
            name=name() if callable(name) else name
            self.geometry_audit=audit_layout(found,profile,cell_name=str(name))
            message=format_audit(self.geometry_audit,self.host.lang)
            if not gf180_solver_ready(self.geometry_audit):
                self.output.setPlainText(message)
                self._update_stage_hint()
                if hasattr(self.host, 'on_geometry_inspected'):
                    self.host.on_geometry_inspected()
                return False  # No electrical model, not a geometry failure.
            import klayout.db as db
            # The following educational resistance model is specifically GF180.
            # It is not silently applied to another PDK or transistor polarity.
            self.inspection=inspect_mos_pcell(db,layout,cell)
            self.grid=rasterize_klayout(db,layout,cell,'34/0',target_cells=qt_int(self.mesh, 'value', 50))
            role_idx = qt_int(self.role, 'currentIndex', 0)
            self.topology=auto_finger_topology(self.grid['mask'],
                  source_parity=1 if role_idx==0 else 0,
                  gate_count=self.inspection['gate_fingers'])
            self.geometry_only=False
            self.solve.setEnabled(True)
            self.open_3d.setEnabled(True)
            self.output.setPlainText(message + '\n\nGF180 educational model available. '
                 'Verified gate/active crossings: {}. Metal1 islands: {}. '
                 'Source islands: {}; Drain islands: {}; Model channels: {}. '
                 'Confirm external D/S connections before solving.'.format(
                    self.inspection['gate_fingers'],len(self.topology['islands']),
                    self.topology['source_island_ids'],self.topology['drain_island_ids'],
                    self.topology['fingers']))
            self.safe_draw()
            self._update_stage_hint()
            if hasattr(self.host, 'on_mos_inspected'):
                self.host.on_mos_inspected()
            return True
        except Exception as exc:
            self.grid=None;self.topology=None;self.inspection=None;self.result=None
            self.geometry_only=True
            self.scene.clear()
            self.output.setPlainText('Layout inspection unavailable: '+str(exc))
            self._update_stage_hint()
            return False

    def _update_stage_hint(self):
        if not self.geometry_only:
            self.step.setText(self.tr('step'))
        else:
            hint={
               'en':'Geometry is inspectable for any PDK with a layer profile. '
                    'DC transistor simulation is currently implemented only for the GF180 NMOS prototype. '
                    'For other technologies use Technology / 2.5D / Connectivity; a PSP/BSIM model and validated extraction are still required.',
               'es':'La geometría puede inspeccionarse con cualquier PDK que tenga perfil de capas. '
                    'La simulación DC de transistor solo existe actualmente para el prototipo NMOS GF180. '
                    'Para otras tecnologías usa Technology / 2.5D / Connectivity; aún faltan el modelo PSP/BSIM y la extracción validada.',
               'nl':'Geometrie kan voor elk PDK met een laagprofiel worden bekeken. '
                    'De DC-transistorsimulatie bestaat voorlopig alleen voor het GF180-NMOS-prototype. '
                    'Gebruik Technology / 2.5D / Connectivity voor andere processen; PSP/BSIM en gevalideerde extractie ontbreken nog.'
            }
            self.step.setText(hint.get(self.host.lang,hint['en']))

    def change_role(self):
        if self.grid is not None:
            try:
                role_idx = qt_int(self.role, 'currentIndex', 0)
                self.topology=auto_finger_topology(self.grid['mask'],
                    source_parity=1 if role_idx==0 else 0,
                    gate_count=self.inspection['gate_fingers'])
                self.result=None;self.safe_draw()
                if hasattr(self.host, 'on_mos_assignment_changed'):
                    self.host.on_mos_assignment_changed()
                self.output.setPlainText('D/S assignment changed. Press Solve DC to calculate.')
            except Exception as exc:self.output.setPlainText('Role change failed: '+str(exc))

    def change_bias(self):
        gate_v = qt_float(self.gate, 'value', 33.0) / 10.0
        temp_v = qt_float(self.temp, 'value', 25.0)
        self.gate_val.setText('{:.1f} V'.format(gate_v))
        self.temp_val.setText('{:.0f} °C'.format(temp_v))
        # Manual first solve, then responsive changes after the solver has been initialized.
        if self.result is not None:self._bias_timer.start(220)

    def run(self):
        if self.grid is None:
            if not self.load_layout():
                # No compatible electrical solver; keep informative geometry audit.
                return
        try:
            gate = qt_float(self.gate, 'value', 33.0) / 10.0
            temp_c = qt_float(self.temp, 'value', 25.0)
            ron_val = qt_float(self.ron, 'text', 1.0)
            vref_val = qt_float(self.vref, 'text', 1.8)
            vth_val = qt_float(self.vth, 'text', 0.5)
            ron = effective_finger_resistance(ron_val, gate, vref_val, vth_val, temp_c=temp_c, alpha_device=0.)
            thickness = qt_float(self.thickness, 'text', 0.5)
            use_pdk = qt_bool(self.use_pdk_metal, 'checked')
            if use_pdk:
                rho = equivalent_bulk_rho(0.09, thickness)
                alpha = GF180_M1['tempco_per_K']
                calmode = 'GF180_spec'
            else:
                rho = qt_float(self.rho, 'text', 1.68e-8)
                alpha = 0.004  # User-mode approximation, not a foundry value.
                calmode = 'user'
            vds = qt_float(self.vds, 'text', 0.1)
            result = solve_transistor(self.grid, self.topology, rho, thickness, ron, vds=vds, temp_c=temp_c, alpha_metal=alpha)
            result['calibration'] = calibration_metadata('GF180MCU', calmode, thickness, temp_c=temp_c)
            result['validation'] = {
                'power_balance_relative': abs(result['total_power_W'] - result['power_IV_W']) / max(abs(result['power_IV_W']), 1e-20),
                'gate_model': 'approximate user-Ron transfer, NOT foundry compact model',
                'device_fingers_are_individual_resistors': True,
                'contact_resistance_included': False,
            }
            self.corner_results = None
            if qt_bool(self.corners, 'checked') and use_pdk and ron != float('inf'):
                self.corner_results = {}
                for corner, rsq in GF180_M1['sheet_resistance_ohm_sq'].items():
                    if corner == 'typ':
                        rcase = result
                    else:
                        rcase = solve_transistor(self.grid, self.topology,
                            equivalent_bulk_rho(rsq, thickness), thickness, ron,
                            vds=vds, temp_c=temp_c, alpha_metal=alpha)
                    self.corner_results[corner] = rcase['resistance_ohm']
                result['metal_corner_sensitivity_ohm'] = self.corner_results
            self.result=result
            self.output.setPlainText('MODEL: {}\n{} finger(s)  |  R_ON/finger = {:.6g} Ω\n'
                 'R_eq = {:.6g} Ω  |  Device only = {:.6g} Ω\nI_D = {:.6g} A  |  Metal P = {:.6g} W  |  Channel P = {:.6g} W\n'
                 'Energy check: P_total={:.6g} W vs V·I={:.6g} W'.format(
                    result['model'],result['fingers'],ron,result['resistance_ohm'],
                    result['device_only_parallel_ohm'],result['total_current_A'],
                    result['metal_power_W'],result['device_power_W'],
                    result['total_power_W'],result['power_IV_W']) +
                 ('\nMETAL Rsq GF180 typical = 0.090 Ω/sq, TC = 0.0033/K. Channel RON remains USER INPUT.' if self.use_pdk_metal.checked else '\nMetal rho USER INPUT; no PDK calibration.') +
                 ('\nR_eq across metal Rsq min/typ/max: {}'.format(self.corner_results) if self.corner_results else '') +
                 ('\nWARNING: VGS above 3.3 V — confirm device rating.' if gate>3.3 else ''))
            self.safe_draw()
            if hasattr(self.host, 'on_mos_solved'):
                self.host.on_mos_solved()
        except Exception as exc:
            self.result=None;self.output.setPlainText('DC analysis failed: '+str(exc))

    def safe_draw(self):
        """Don't discard a numerically valid result when a Qt drawing method is missing."""
        try:
            self.draw()
        except Exception as exc:
            self.output.appendPlainText('2D preview unavailable on this Qt build: ' + str(exc))

    def draw(self):
        self.scene.clear()
        if self.grid is None or self.topology is None:
            self.pin_legend.setText('')
            return
        self.pin_legend.setText('Metal1 landing islands: ' + ', '.join(
            ('S' if i+1 in self.topology['source_island_ids'] else 'D') + str(i+1)
            for i in range(len(self.topology['islands']))) +
            '. Green markers = Source; red markers = Drain. Confirm the external connections.')
        mask=self.grid['mask'];nx=len(mask[0]);ny=len(mask);scale=9.
        jmap=self.result['jmap'] if self.result else {}
        maxj=(max(jmap.values()) or 1.) if jmap else 1.
        from peoc_toolkit_resistance_ui import _gradient_color
        for y,row in enumerate(mask):
            for x,on in enumerate(row):
                if not on:continue
                color=_gradient_color(jmap.get((x,y),0.)/maxj) if jmap else QColor(95,145,190)
                self.scene.addRect(x*scale,(ny-1-y)*scale,scale,scale,QPen(color),QBrush(color))
        for i,p in enumerate(self.topology['island_pins']):
            is_source=i+1 in self.topology['source_island_ids']
            col=QColor(25,160,85) if is_source else QColor(215,65,55)
            x,y=p;xx=x*scale;yy=(ny-1-y)*scale
            self.scene.addEllipse(xx-3,yy-3,scale+6,scale+6,QPen(col),QBrush(col))
            # The KLayout Qt compatibility layer does not expose QGraphicsTextItem.setPos
            # consistently. Mark pins using colored circles and list their IDs in the
            # status panel instead of attempting to move scene text items.
        if self.result:
            # Current arrows are computed using the gradient of solved metal potentials.
            vec=self.result['jvectors'];hop=max(2,int(max(nx,ny)/14))
            for (x,y), (jx,jy) in vec.items():
                if x%hop or y%hop:continue
                length=hypot(jx,jy)
                if length<maxj*0.03:continue
                sign = -1. if qt_int(self.arrow_direction, 'currentIndex', 0) == 1 else 1.
                dx,dy=sign*6.*jx/length,sign*6.*jy/length
                cx=(x+.5)*scale;cy=(ny-y-.5)*scale
                ax=cx-dx;ay=cy+dy;bx=cx+dx;by=cy-dy
                pen=QPen(QColor(25,25,25))
                self.scene.addLine(ax,ay,bx,by,pen)
                ux=(bx-ax)/(2.*length if length>0 else 1.)
                uy=(by-ay)/(2.*length if length>0 else 1.)
                # Normalize by displayed arrow length, not physical-current units.
                norm=hypot(bx-ax,by-ay) or 1.
                ux=(bx-ax)/norm;uy=(by-ay)/norm
                hx=-ux*4.-uy*2.5;hy=-uy*4.+ux*2.5
                kx=-ux*4.+uy*2.5;ky=-uy*4.-ux*2.5
                self.scene.addLine(bx,by,bx+hx,by+hy,pen)
                self.scene.addLine(bx,by,bx+kx,by+ky,pen)
        self.scene.setSceneRect(0,0,nx*scale,ny*scale)
        try:self.preview.fitInView(self.scene.sceneRect(),1)
        except Exception:pass

    def pick_island(self,scene_x,scene_y):
        if self.grid is None or self.topology is None:return
        nx=len(self.grid['mask'][0]);ny=len(self.grid['mask']);step=9.
        x=int(scene_x/step);y=ny-1-int(scene_y/step)
        for index,group in enumerate(self.topology['islands']):
            if (x,y) in group:
                self.role.setCurrentIndex(1 if index%2==0 else 0)
                self.output.setPlainText('Selected island {} as Source; roles alternate across the finger row. Confirm the PCell wiring before solving.'.format(index+1))
                return

    def show_3d(self):
        if self.result is None:
            self.output.setPlainText('Solve DC first before opening the 3D field preview.')
            return
        try:
            from peoc_toolkit_3d import Field3DViewer
            if self.viewer_3d is None:
                self.viewer_3d=Field3DViewer()
            import klayout.db as db
            ctx=self.host.active_context()
            if ctx is None:raise ValueError('No active layout.')
            layout,cell=ctx
            self.viewer_3d.set_result(self.result,layout,cell,self.host.selected_profile(),db)
            self.viewer_3d.show()
        except Exception as exc:
            self.output.appendPlainText('3D preview unavailable: '+str(exc))

    def export_data(self):
        if not self.result:
            self.output.setPlainText('Solve DC first; there is no result to export.')
            return
        try:
            paths=export_device_result(self.result,self.host.STATE_DIR/'reports')
            self.output.appendPlainText('Saved: {} and {}'.format(*paths))
        except Exception as exc:
            self.output.appendPlainText('Export failed: '+str(exc))
