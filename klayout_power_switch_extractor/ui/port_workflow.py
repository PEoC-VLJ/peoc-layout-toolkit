"""Capture/topology/physical-solve orchestration; no legacy numerical fallback.

Qt callbacks adapt the existing v0.3.3 controls to v0.4 passive PEX. Physics stays
in geometry.physical_layout and resistance.physical_network, not in this class.
"""
from __future__ import annotations
from pathlib import Path
import hashlib
import json
import math

from ..geometry.layout_loader import LayoutLoader
from ..geometry.terminal_ports import prop, from_object_selection, port_via_diagnostics
from .mos_workflow import MosWorkflow


class CapturedPortWorkflow(MosWorkflow):
    def _init_port_workflow(self):
        self._port_layout = None
        self._capture_view = None
        self._capture_context = None
        self._metal_net_report = None
        self._port_views = {}
        self._port_scenes = {}
        self.last_passive_result = None
        self._passive_context = None
        self._passive_mesh_size_um = 0.5
        self.mesh_size_input = None
        self._contact_mode = 'full_plane'
        self._contact_footprints = {'D': (), 'S': ()}
        self._ruler_choice_context = None
        self._ruler_choice_snapshots = {}

    def _pya_backend(self):
        from .dialogs import pya
        return pya

    def _present_diagnostic(self, short, detail):
        if getattr(self, 'lbl_status', None) is not None:
            self.lbl_status.setText(short[:160])
        if getattr(self, 'results_edit', None) is not None:
            self.results_edit.setPlainText(detail)

    def _connectivity_rules(self):
        from ..geometry.connectivity import get_starter_rules, validate_connectivity_rules
        profile = self.profile_store.load(self.get_selected_profile_key())
        rules = profile.get('connectivity_rules') or get_starter_rules(profile.get('technology', ''))
        if rules is None:
            raise ValueError('No explicit metal/via connectivity rules for this Technology Profile')
        validate_connectivity_rules(rules)
        return rules

    def _port_geometry_key(self):
        from ..geometry.physical_layout import extract_geometry
        if self.layout_loader is None:
            raise ValueError('No port layout is loaded')
        profile = self.profile_store.load(self.get_selected_profile_key())
        snap = extract_geometry(self.layout_loader, profile['layers'], cell_name=self.get_selected_cell())
        record = dict(layout_identity=id(self.layout_loader.layout),
                      cell=self.get_selected_cell(), profile_key=self.get_selected_profile_key(),
                      profile=profile, geometry=snap.provenance)
        return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()

    def port_signature(self):
        return [(key, port.layer_id, port.cellview_index, port.top_cell_index,
                 [str(poly) for poly in port.polygons])
                for key, port in sorted(getattr(self, '_terminal_ports', {}).items())]

    def live_selection_signature(self):
        if self._capture_view is None: return None
        return tuple((prop(s,'cv_index'),prop(s,'top'),prop(s,'layer'),
                      str(prop(s,'source_trans')),str(prop(s,'shape')))
                     for s in prop(self._capture_view,'object_selection',()))

    def reset_port_capture(self, reason=None):
        self._ruler_choice_context=None
        self._ruler_choice_snapshots={}
        self._ruler_choice_ids=[None]
        combo=getattr(self,'contact_ruler_combo',None)
        if combo is not None:
            combo.clear();combo.addItem('Exactly one selected ruler')
        self._contact_footprints = {'D': (), 'S': ()}
        self._terminal_ports = {}
        self._terminal_audits = {}
        self._capture_context = None
        self._port_layout = None
        self._capture_view = None
        self._sheet_electrodes = None
        self.invalidate_results()
        if getattr(self, '_port_views', {}):
            self._refresh_port_views()
        if reason:
            self._present_diagnostic('Electrodes invalidated; recapture D/S.', reason)

    def _assert_port_context(self):
        if getattr(self, '_capture_context', None) is None:
            raise ValueError('No current electrode context; capture D/S first')
        reason = None
        try:
            if self._capture_view is not None:
                backend = self._pya_backend()
                win = prop(prop(backend.Application, 'instance'), 'main_window')
                view = prop(win, 'current_view')
                if view is None or view != self._capture_view:
                    raise ValueError('The active layout view changed or closed')
                cv = prop(view, 'active_cellview')
                if cv is None or prop(cv, 'layout') != self._port_layout:
                    raise ValueError('The active cellview layout changed or closed')
                index = prop(view, 'active_cellview_index', None)
                if index is not None and any(p.cellview_index != int(index) for p in self._terminal_ports.values()):
                    raise ValueError('The active cellview index changed')
                cell = prop(cv, 'cell', None)
                if cell is not None and any(p.top_cell_index != int(prop(cell, 'cell_index')) for p in self._terminal_ports.values()):
                    raise ValueError('The displayed top cell changed')
            if self._capture_context != self._port_geometry_key():
                raise ValueError('GDS bytes, database geometry, selected cell or Technology Profile changed')
        except Exception as exc:
            reason = str(exc)
        if reason:
            self.reset_port_capture(reason)
            raise ValueError('Stale port context: ' + reason)

    def set_captured_ports(self, layout_input, ports):
        """Headless bridge for TerminalPort snapshots, using the same GUI checks.

        D/S footprints remain separate from the underlying conductor polygons.
        Every selected patch is retained; no bounding-box electrode is generated.
        """
        if not ports or set(ports) - {'D', 'S'}:
            raise ValueError('Expected captured D and/or S terminal ports')
        contexts = {(p.cellview_index, p.top_cell_index) for p in ports.values()}
        if len(contexts) != 1:
            raise ValueError('D/S cellview/top-cell contexts differ')
        self.set_layout(layout_input)
        top_index = next(iter(ports.values())).top_cell_index
        cell = self.layout_loader.layout.cell(top_index)
        if cell is None:
            raise ValueError('Captured top cell is absent from this layout')
        self.set_selected_cell(cell.name)
        rules = self._connectivity_rules()
        for key, port in ports.items():
            if key != port.terminal or not port.polygons or port.layer_id not in rules['conductors']:
                raise ValueError('Empty, mislabeled or unmapped electrode')
        self._terminal_ports = dict(ports)
        self._contact_footprints = {'D': (), 'S': ()}
        self._port_layout = self.layout_loader.layout
        self._terminal_audits = {k: port_via_diagnostics(p, self._port_layout, self._pya_backend(), rules)
                                 for k, p in ports.items()}
        self._capture_context = self._port_geometry_key()
        self._refresh_port_views()

    def capture_terminal(self, terminal):
        try:
            return self._capture_terminal(terminal)
        except Exception as exc:
            self._present_diagnostic('Electrode capture failed; no inferred replacement.', str(exc))
            raise

    def _capture_terminal(self, terminal):
        backend = self._pya_backend()
        if backend is None or not hasattr(backend, 'Application'):
            raise RuntimeError('Native KLayout GUI selection is required')
        app = prop(backend.Application, 'instance')
        view = prop(prop(app, 'main_window'), 'current_view')
        if view is None:
            raise ValueError('Open a layout and select electrode polygons')
        selections = list(prop(view, 'object_selection') or [])
        rules = self._connectivity_rules()
        port = from_object_selection(terminal, selections, backend, rules['conductors'])
        layout = prop(selections[0], 'layout')
        # Refuse stale native shape handles before they can become electrodes.
        no,dt=map(int,port.layer_id.split('/'))
        actual=backend.Region(layout.cell(port.top_cell_index).begin_shapes_rec(layout.find_layer(no,dt)))
        for poly in port.polygons:
            if not (backend.Region(poly)-actual).is_empty():
                raise ValueError('Captured shape does not match active database geometry; recapture current selection')
        # Never combine captures from two databases with equal cell index numbers.
        existing = dict(self._terminal_ports)
        if existing:
            try:
                self._assert_port_context()
            except ValueError:
                existing = {}
            if layout != self._port_layout or view != self._capture_view or any(
                    (p.cellview_index, p.top_cell_index) != (port.cellview_index, port.top_cell_index)
                    for p in existing.values()):
                existing = {}
        loader = self.layout_loader if self.layout_loader is not None and self.layout_loader.layout == layout else LayoutLoader(layout=layout)
        cv = prop(view, 'active_cellview', None)
        filename = prop(cv, 'filename', None) if cv is not None else None
        if filename and Path(filename).is_file():
            loader.file_path = Path(filename)
        self.set_layout(loader)
        self.set_selected_cell(layout.cell(port.top_cell_index).name)
        existing[terminal] = port
        self._contact_footprints[terminal] = ()
        self._terminal_ports = existing
        self._port_layout = layout
        self._capture_view = view
        self._terminal_audits = {k: port_via_diagnostics(p, layout, backend, rules) for k, p in existing.items()}
        self._capture_context = self._port_geometry_key()
        if getattr(self, 'terminal_label', None) is not None:
            self.terminal_label.setText(' | '.join(f'{k}: {p.description}' for k, p in sorted(existing.items())))
        self._present_diagnostic(f'{terminal} captured; previews are geometric snapshots.',
                                 'Check all selected metal nets or solve passive D/S resistance. MOS R_ON is not included.')
        self._refresh_port_views()
        return port

    def _refresh_port_views(self):
        if not getattr(self, '_port_views', {}):
            return
        if set(self._port_views) != {'D', 'S'} or set(self._port_scenes) != {'D', 'S'}:
            self._present_diagnostic('Ports captured; native graphics preview unavailable.',
                                     'The Qt binding did not construct both preview panels. Electrode geometry is retained unchanged.')
            return
        from .port_previews import draw_port_previews
        dbu = float(prop(self._port_layout, 'dbu')) if self._port_layout is not None else 1.0
        try:
            warnings = draw_port_previews(self._pya_backend(), self._port_views, self._port_scenes,
                                          self._terminal_ports, dbu, self._contact_footprints if self._contact_mode=='local' else {})
        except (AttributeError, TypeError, RuntimeError) as exc:
            self._present_diagnostic('Ports captured; native graphics preview unavailable.', str(exc))
            return
        if warnings:
            self._present_diagnostic('Exact preview has binding limitations.', '\n'.join(warnings))

    def _on_check_metal_nets_clicked(self):
        try:
            return self.check_selected_metal_nets()
        except Exception as exc:
            self._present_diagnostic('Metal-only connectivity check failed.', str(exc))

    def check_selected_metal_nets(self):
        self._assert_port_context()
        if set(self._terminal_ports) != {'D', 'S'}:
            raise ValueError('Capture both D and S electrodes')
        from ..geometry.port_net_probes import probes_for_port, summarize_port_nets
        from ..geometry.connectivity import extract_connectivity, format_connectivity_report
        probes = [probe for terminal in ('D', 'S') for probe in
                  probes_for_port(self._terminal_ports[terminal], self._port_layout, self._pya_backend())]
        found = {f'{int(prop(i,"layer"))}/{int(prop(i,"datatype"))}' for i in prop(self._port_layout, 'layer_infos')}
        top = self._terminal_ports['D'].top_cell_index
        report = extract_connectivity(self._port_layout, self._port_layout.cell(top), found,
                                      self._connectivity_rules(), probes)
        report['interpretation'] = summarize_port_nets(report)
        self._metal_net_report = report
        self._present_diagnostic(report['interpretation'], report['interpretation'] + '\n\n' +
                                 format_connectivity_report(report) + '\nNo MOS R_ON is computed by this topology check.')
        return report

    def _get_passive_mesh_size(self):
        from .qtcompat import qt_str
        value = float(qt_str(self.mesh_size_input, 'text')) if self.mesh_size_input is not None else self._passive_mesh_size_um
        if not math.isfinite(value) or value <= 0:
            raise ValueError('Passive mesh target must be finite and positive')
        return value

    def set_contact_mode(self, mode):
        if mode not in ('local', 'full_plane'): raise ValueError('Unknown electrode boundary mode')
        self._contact_mode = mode
        self.invalidate_results()
        self._refresh_port_views()

    def set_contact_footprints(self, terminal, footprints):
        self._assert_port_context()
        port=self._terminal_ports.get(terminal)
        if port is None: raise ValueError('Capture the selected conductor first')
        patches=tuple(p.validate(port,self.layout_loader.dbu) for p in footprints)
        self._contact_footprints[terminal]=patches
        self.invalidate_results()
        self._refresh_port_views()
        return patches

    def capture_contact_annotation(self, terminal, annotation_id=None):
        """Read one explicitly identified ruler: two points rectangle; 3+ polygon.

        Ruler points are top-view micrometres, independent of selection hierarchy.
        Neither annotations nor shapes are changed, registered or persisted here.
        """
        from ..geometry.contact_footprints import ContactFootprint
        from ..geometry.ruler_contacts import choose_ruler
        from dataclasses import replace
        self._assert_port_context()
        if self._capture_view is None: raise ValueError('Capture metal from the active KLayout view first')
        ruler=choose_ruler(self._capture_view,annotation_id)
        pts=ruler.points_um
        if len(pts)==2:
            (x,y),(xx,yy)=pts
            patch=ContactFootprint.rectangle(terminal,min(x,xx),min(y,yy),abs(xx-x),abs(yy-y))
        else:
            patch=ContactFootprint(terminal,tuple(pts))
        patch=replace(patch,source_ruler_id=ruler.annotation_id,label=f'Ruler #{ruler.annotation_id}')
        if any(p.polygon==patch.polygon and p.holes==patch.holes for p in self._contact_footprints[terminal]):
            raise ValueError('Identical contact footprint already captured for this terminal')
        patches=self.set_contact_footprints(terminal,self._contact_footprints[terminal]+(patch,))
        self.set_contact_mode('local')
        if getattr(self,'contact_mode_combo',None) is not None: self.contact_mode_combo.setCurrentIndex(1)
        self._present_diagnostic(f'{terminal}: {len(patches)} local contact(s)',
            'Local contact boundary active. Yellow preview contours show voltage patches. GDS unchanged.')
        return patch

    def _on_contact_annotation(self, terminal):
        try:
            from .qtcompat import qt_get
            combo=getattr(self,'contact_ruler_combo',None)
            index=int(qt_get(combo,'currentIndex',0))
            ids=getattr(self,'_ruler_choice_ids',[None])
            identifier=ids[index] if 0<=index<len(ids) else None
            if identifier is not None:
                from ..geometry.ruler_contacts import choose_ruler
                if self._ruler_choice_context!=(id(self._capture_view),self._capture_context) or choose_ruler(self._capture_view,identifier).points_um!=self._ruler_choice_snapshots.get(identifier):
                    raise ValueError('Ruler choice changed or belongs to another view; refresh ruler IDs')
            return self.capture_contact_annotation(terminal,identifier)
        except Exception as exc: self._present_diagnostic('Contact capture failed',str(exc))

    def refresh_contact_rulers(self):
        from ..geometry.ruler_contacts import snapshot_rulers
        self._assert_port_context()
        if self._capture_view is None: raise ValueError('Capture native metal before listing rulers')
        rulers=snapshot_rulers(self._capture_view)
        combo=getattr(self,'contact_ruler_combo',None)
        self._ruler_choice_ids=[None]+[r.annotation_id for r in rulers]
        self._ruler_choice_context=(id(self._capture_view),self._capture_context)
        self._ruler_choice_snapshots={r.annotation_id:r.points_um for r in rulers}
        if combo is not None:
            combo.clear();combo.addItem('Exactly one selected ruler')
            for r in rulers: combo.addItem(f'Ruler #{r.annotation_id}: {r.points_um}')
        return rulers

    def run_passive_extraction(self, *, mesh_size_um=None):
        self.invalidate_results()
        self._assert_port_context()
        if set(self._terminal_ports) != {'D', 'S'}:
            raise ValueError('Capture both D and S electrodes before passive extraction')
        from ..geometry.mesh import extract_polygon_coordinates
        from ..resistance.physical_network import (ElectrodeGroup, electrical_config_from_profile,
                                                   extract_passive_resistance)
        from .qtcompat import qt_str
        if mesh_size_um is not None:
            self._passive_mesh_size_um = float(mesh_size_um)
            if self.mesh_size_input is not None:
                self.mesh_size_input.setText(str(mesh_size_um))
        groups = {}
        for key, port in self._terminal_ports.items():
            patches = tuple((tuple(outer), tuple(tuple(h) for h in holes))
                            for outer, holes in (extract_polygon_coordinates(p, self.layout_loader.dbu) for p in port.polygons))
            groups[key] = ElectrodeGroup(port.layer_id, patches, key)
        if self._contact_mode=='local':
            for key,port in self._terminal_ports.items():
                contacts=self._contact_footprints[key]
                if not contacts: raise ValueError(f'Local contact mode requires at least one {key} footprint')
                for patch in contacts: patch.validate(port,self.layout_loader.dbu)
                groups[key]=ElectrodeGroup(port.layer_id,tuple((p.polygon,p.holes) for p in contacts),key)
        profile = self.profile_store.load(self.get_selected_profile_key())
        electrical = profile.get('electrical_network') or electrical_config_from_profile(profile, self._connectivity_rules())
        voltage = float(qt_str(self.vds_input, 'text')) if self.vds_input is not None else self.get_vds()
        if not math.isfinite(voltage) or voltage <= 0:
            raise ValueError('Passive VDS must be finite and positive')
        result = extract_passive_resistance(self.layout_loader, electrical, groups['S'], groups['D'],
                                            cell_name=self.get_selected_cell(),
                                            mesh_size_um=self._get_passive_mesh_size(), voltage_v=voltage)
        result.provenance.update(ui_context=self._capture_context, requested_vgs_v=self.get_vgs(),
                                 electrode_boundary_mode=self._contact_mode,
                                 local_contact_footprints={k:[p.__dict__ for p in v] for k,v in self._contact_footprints.items()} if self._contact_mode=='local' else {},
                                 selected_resistive_conductors=self.port_signature(),
                                 requested_temperature_c=self.get_temperature(),
                                 bias_scope='Only VDS applied. VGS/MOS and temperature correction are not simulated.')
        self.last_passive_result = result
        self._passive_context = self._context_key()
        self._present_diagnostic(f'{result.status}: passive metal/cut model; MOS R_ON unavailable.',
            f'Passive resistance: {result.passive_resistance_ohm} ohm\nCurrent: {result.current_a} A\n'
            f'Power: {result.power_w} W\nKCL relative error: {result.kcl_relative_error}\n'
            f'Power relative error: {result.power_relative_error}\n\n' + json.dumps(result.provenance, indent=2))
        return result

    def export_passive_report(self, output_path):
        self._assert_port_context()
        if self.last_passive_result is None or self._passive_context != self._context_key():
            self.invalidate_results()
            raise RuntimeError('Passive analysis inputs changed or no solution exists; solve again')
        from ..reporting.passive_report import write_passive_report
        return write_passive_report(self.last_passive_result, output_path)
