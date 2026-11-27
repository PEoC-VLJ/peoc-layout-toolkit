"""KLayout Qt5 Profile Manager widget. Runs only inside KLayout's GUI."""
import copy
from pathlib import Path

from klayout.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QComboBox, QLineEdit, QTableWidget, QTableWidgetItem,
    QFileDialog)
from peoc_toolkit_profiles import compare_layers, update_from_rows

FIELDS = ['id', 'name', 'kind', 'z_start_um', 'height_um', 'z_top_um',
          'color', 'material', 'resistivity_ohm_m', 'temperature_coefficient_per_K',
          'z_source', 'thickness_source']
HEADERS = ['GDS L/D', 'Layer name', 'Kind', 'Z start (µm)', 'Height (µm)',
           'Z top (µm)', 'RGB 0x...', 'Material', 'Resistivity (Ω·m)', 'T coeff. (1/K)',
           'Z provenance', 'Thickness provenance']


def qt_property(widget, name, default=''):
    """Read KLayout Qt property bindings that may be values or methods.

    KLayout 0.30.x bindings can expose QTableWidget.rowCount/currentRow
    as integer properties rather than the methods used in regular PyQt.
    """
    if widget is None or not hasattr(widget, name):
        return default
    value = getattr(widget, name)
    if callable(value):
        try:
            return value()
        except TypeError:
            return value
    return value


def get_text(widget):
    return str(qt_property(widget, 'text'))


class ProfileManagerUI:
    def __init__(self, parent, store, settings, on_change):
        self.widget = QWidget(parent)
        self.store = store
        self.settings = settings
        self.on_change = on_change
        self.key = None
        self.document = None
        self.dirty = False
        self.loading = False
        self.found = {}
        self.lang = settings.get('language', 'en')

        root = QVBoxLayout(self.widget)
        top = QHBoxLayout()
        self.selector_label = QLabel(self.widget)
        self.selector = QComboBox(self.widget)
        top.addWidget(self.selector_label)
        top.addWidget(self.selector)
        root.addLayout(top)

        tech = QHBoxLayout()
        self.tech_label = QLabel(self.widget)
        self.tech_name = QLineEdit(self.widget)
        tech.addWidget(self.tech_label)
        tech.addWidget(self.tech_name)
        root.addLayout(tech)

        self.info = QLabel(self.widget)
        self.info.setWordWrap(True)
        root.addWidget(self.info)
        self.table = QTableWidget(self.widget)
        self.table.setColumnCount(len(HEADERS))
        self.table.setHorizontalHeaderLabels(HEADERS)
        self.table.setMinimumWidth(360)
        root.addWidget(self.table)

        row_tools = QHBoxLayout()
        self.add = QPushButton(self.widget)
        self.remove = QPushButton(self.widget)
        self.save = QPushButton(self.widget)
        self.reload = QPushButton(self.widget)
        for button in (self.add, self.remove, self.save, self.reload):
            row_tools.addWidget(button)
        root.addLayout(row_tools)

        new_row = QHBoxLayout()
        self.new_id = QLineEdit(self.widget)
        self.new_id.setPlaceholderText('e.g. my_ihp_stack')
        self.duplicate = QPushButton(self.widget)
        self.import_button = QPushButton(self.widget)
        self.export_button = QPushButton(self.widget)
        self.delete_button = QPushButton(self.widget)
        for obj in (self.new_id, self.duplicate, self.import_button):
            new_row.addWidget(obj)
        root.addLayout(new_row)
        other_row = QHBoxLayout()
        other_row.addWidget(self.export_button)
        other_row.addWidget(self.delete_button)
        root.addLayout(other_row)

        self.state = QLabel(self.widget)
        self.state.setWordWrap(True)
        root.addWidget(self.state)
        self.selector.currentIndexChanged = lambda index: self.select_changed(index)
        self.tech_name.textChanged = lambda text: self.mark_dirty()
        self.table.itemChanged = lambda item: self.mark_dirty()
        self.add.clicked = lambda checked: self.add_row()
        self.remove.clicked = lambda checked: self.remove_row()
        self.save.clicked = lambda checked: self.save_current()
        self.reload.clicked = lambda checked: self.reload_current()
        self.duplicate.clicked = lambda checked: self.duplicate_current()
        self.import_button.clicked = lambda checked: self.import_profile()
        self.export_button.clicked = lambda checked: self.export_profile()
        self.delete_button.clicked = lambda checked: self.delete_current()
        self.retranslate(self.lang)
        self.refresh_list(select=settings.get('active_profile', 'gf180mcu_educational_profile'))

    def t(self, en, es):
        if self.lang == 'es':
            return es
        if self.lang == 'nl':
            dutch = {
                'Profile:':'Profiel:', 'Technology:':'Technologie:',
                'Add layer':'Laag toevoegen', 'Remove row':'Rij verwijderen',
                'Validate & save':'Valideren en opslaan', 'Reload':'Herladen',
                'Duplicate as ID':'Dupliceren als ID', 'Import JSON':'JSON importeren',
                'Export JSON':'JSON exporteren', 'Delete':'Verwijderen',
                'Layer coverage: ':'Laagdekking: ', '. Unmapped: ':'. Niet gekoppeld: ',
                'Saved and validated: ':'Opgeslagen en gevalideerd: ',
                'Validation failed: ':'Validatie mislukt: ',
                'Save or reload unsaved changes first.':'Sla wijzigingen op of laad opnieuw.',
                'Profile duplicated: ':'Profiel gedupliceerd: ',
                'Save or reload changes first.':'Sla wijzigingen op of laad opnieuw.',
                'Profile imported: ':'Profiel geïmporteerd: ',
                'Import failed: ':'Import mislukt: ',
                'Save changes before exporting.':'Sla wijzigingen op voordat je exporteert.',
                'Exported to: ':'Geëxporteerd naar: ',
                'Export failed: ':'Export mislukt: ',
                'To delete, type the exact profile ID into the ID field first.':'Typ eerst de exacte profiel-ID om te verwijderen.',
                'Profile deleted.':'Profiel verwijderd.',
                'Unsaved changes.':'Niet-opgeslagen wijzigingen.',
                'Unsaved changes: save or reload before switching.':'Niet-opgeslagen wijzigingen: opslaan of herladen voor wisselen.',
                'Profile loaded; changes are not saved until Validate & save.':'Profiel geladen; klik Valideren en opslaan om wijzigingen op te slaan.',
                'Select a row first.':'Selecteer eerst een rij.',
            }
            return dutch.get(en, en)
        return en

    def retranslate(self, lang):
        self.lang = lang
        self.selector_label.setText(self.t('Profile:', 'Perfil:'))
        self.tech_label.setText(self.t('Technology:', 'Tecnología:'))
        self.add.setText(self.t('Add layer', 'Añadir capa'))
        self.remove.setText(self.t('Remove row', 'Borrar fila'))
        self.save.setText(self.t('Validate & save', 'Validar y guardar'))
        self.reload.setText(self.t('Reload', 'Recargar'))
        self.duplicate.setText(self.t('Duplicate as ID', 'Duplicar con ID'))
        self.import_button.setText(self.t('Import JSON', 'Importar JSON'))
        self.export_button.setText(self.t('Export JSON', 'Exportar JSON'))
        self.delete_button.setText(self.t('Delete', 'Eliminar'))
        self.table.setHorizontalHeaderLabels(
            HEADERS if lang == 'en' else
            (['GDS L/D', 'Nombre', 'Tipo', 'Z inicial (µm)', 'Altura (µm)',
              'Z superior (µm)', 'Color RGB', 'Material', 'Resistividad (Ω·m)',
              'Coef. T (1/K)', 'Origen Z', 'Origen espesor'] if lang == 'es'
             else ['GDS L/D', 'Naam', 'Type', 'Z-begin (µm)', 'Hoogte (µm)',
                   'Z-top (µm)', 'RGB-kleur', 'Materiaal', 'Resistiviteit (Ω·m)',
                   'T-coëff. (1/K)', 'Bron Z', 'Bron dikte']))
        self.update_info()

    def update_info(self):
        if self.key is None:
            self.info.setText('')
            return
        hint = ('Bewerk de laagkoppeling in de tabel. Gebruik Hoogte of Z-top, niet beide. '
                'Fysieke coördinaten moeten met het PDK gevalideerd worden. Profiel-ID: ') if self.lang == 'nl' else self.t(
            'Edit mapping in the table. Use either Height or Z top, not both. '
            'Physical coordinates require PDK validation. Profile ID: ',
            'Edita el mapping en la tabla. Usa Height o Z top, nunca ambos. '
            'Las coordenadas físicas requieren validación del PDK. ID de perfil: '
        )
        self.info.setText(hint + self.key)

    def refresh_list(self, select=None):
        self.loading = True
        items = self.store.list()
        self.selector.clear()
        for item in items:
            self.selector.addItem(item['display'])
        keys = [item['key'] for item in items]
        preferred = select if select in keys else ('gf180mcu_educational_profile' if
            'gf180mcu_educational_profile' in keys else (keys[0] if keys else None))
        self.selector.setCurrentIndex(keys.index(preferred) if preferred else -1)
        self.loading = False
        self.load_key(preferred)

    def select_changed(self, index):
        if self.loading:
            return
        items = self.store.list()
        if not 0 <= index < len(items):
            return
        new_key = items[index]['key']
        if self.dirty:
            self.set_status(self.t('Unsaved changes: save or reload before switching.',
                                  'Cambios sin guardar: guarda o recarga antes de cambiar.'))
            self.loading = True
            current_keys = [item['key'] for item in items]
            self.selector.setCurrentIndex(current_keys.index(self.key))
            self.loading = False
            return
        self.load_key(new_key)

    def load_key(self, key):
        if not key:
            return
        try:
            doc = self.store.load(key)
        except Exception as exc:
            self.set_status(self.t('Cannot load profile: ', 'No se puede abrir el perfil: ') + str(exc))
            return
        self.loading = True
        self.key = key
        self.document = doc
        self.tech_name.setText(str(doc.get('technology', key)))
        self.table.setRowCount(0)
        for layer_id, cfg in doc['layers'].items():
            self.add_row({
                'id': layer_id, 'name': cfg['name'], 'kind': cfg['kind'],
                'z_start_um': cfg['z_start_um'],
                'height_um': cfg.get('height_um', ''), 'z_top_um': cfg.get('z_top_um', ''),
                'color': cfg['color'], 'material': cfg.get('material', ''),
                'resistivity_ohm_m': cfg.get('resistivity_ohm_m') if cfg.get('resistivity_ohm_m') is not None else '',
                'temperature_coefficient_per_K': cfg.get('temperature_coefficient_per_K') if cfg.get('temperature_coefficient_per_K') is not None else '',
                'z_source': cfg.get('z_source', ''),
                'thickness_source': cfg.get('thickness_source', '')})
        self.loading = False
        self.dirty = False
        self.update_info()
        self.set_status(self.t('Profile loaded; changes are not saved until Validate & save.',
                               'Perfil cargado; los cambios no se guardan hasta Validar y guardar.'))
        self.on_change(key)
        self.set_found(self.found)

    def mark_dirty(self):
        if self.loading:
            return
        self.dirty = True
        self.set_status(self.t('Unsaved changes.', 'Cambios sin guardar.'))

    def set_status(self, message):
        self.state.setText(str(message))

    def add_row(self, data=None):
        row = int(qt_property(self.table, 'rowCount', 0))
        self.table.insertRow(row)
        if data is None:
            data = {'id': '99/0', 'name': 'New layer', 'kind': 'generic',
                    'z_start_um': '0.0', 'height_um': '0.1', 'color': '0x777777',
                    'z_source': 'illustrative', 'thickness_source': 'illustrative'}
        for i, name in enumerate(FIELDS):
            self.table.setItem(row, i, QTableWidgetItem(str(data.get(name, ''))))
        self.mark_dirty()

    def remove_row(self):
        row = int(qt_property(self.table, 'currentRow', -1))
        if row < 0:
            self.set_status(self.t('Select a row first.', 'Selecciona una fila.'))
            return
        self.table.removeRow(row)
        self.mark_dirty()

    def rows(self):
        out = []
        count = int(qt_property(self.table, 'rowCount', 0))
        for row in range(count):
            data = {}
            for col, name in enumerate(FIELDS):
                item = self.table.item(row, col)
                if item is None:
                    data[name] = ''
                else:
                    data[name] = str(qt_property(item, 'text', '')).strip()
            out.append(data)
        return out

    def save_current(self):
        if not self.document:
            return
        try:
            profile = update_from_rows(self.document, self.rows(), technology=get_text(self.tech_name))
            self.store.save(self.key, profile)
            self.document = profile
            self.dirty = False
            self.set_status(self.t('Saved and validated: ', 'Guardado y validado: ') + self.key)
            self.on_change(self.key)
            self.set_found(self.found)
        except Exception as exc:
            self.set_status(self.t('Validation failed: ', 'Error de validación: ') + str(exc))

    def reload_current(self):
        self.dirty = False
        self.load_key(self.key)

    def duplicate_current(self):
        new_key = get_text(self.new_id).strip()
        try:
            if self.dirty:
                raise ValueError(self.t('Save or reload unsaved changes first.',
                                        'Guarda o recarga los cambios antes.'))
            self.store.duplicate(self.key, new_key, technology_name=new_key)
            self.refresh_list(select=new_key)
            self.set_status(self.t('Profile duplicated: ', 'Perfil duplicado: ') + new_key)
        except Exception as exc:
            self.set_status(str(exc))

    def import_profile(self):
        if self.dirty:
            self.set_status(self.t('Save or reload changes first.', 'Guarda o recarga antes.'))
            return
        path = QFileDialog.getOpenFileName(self.widget, 'Import profile JSON', str(self.store.directory), 'JSON (*.json)')
        if not path:
            return
        try:
            key = self.store.import_file(str(path))
            self.refresh_list(select=key)
            self.set_status(self.t('Profile imported: ', 'Perfil importado: ') + key)
        except Exception as exc:
            self.set_status(self.t('Import failed: ', 'Error al importar: ') + str(exc))

    def export_profile(self):
        if self.dirty:
            self.set_status(self.t('Save changes before exporting.', 'Guarda antes de exportar.'))
            return
        path = QFileDialog.getSaveFileName(self.widget, 'Export profile JSON',
                  str(self.store.directory.parent / (self.key + '_export.json')), 'JSON (*.json)')
        if not path:
            return
        try:
            self.store.export_file(self.key, path)
            self.set_status(self.t('Exported to: ', 'Exportado a: ') + str(path))
        except Exception as exc:
            self.set_status(self.t('Export failed: ', 'Error al exportar: ') + str(exc))

    def delete_current(self):
        try:
            if self.dirty:
                raise ValueError(self.t('Save or reload changes first.', 'Guarda o recarga antes.'))
            if get_text(self.new_id).strip() != self.key:
                raise ValueError(self.t('To delete, type the exact profile ID into the ID field first.',
                                        'Para borrar, escribe el ID exacto del perfil en el campo ID.'))
            self.store.remove(self.key)
            self.refresh_list(select='gf180mcu_educational_profile')
            self.set_status(self.t('Profile deleted.', 'Perfil eliminado.'))
        except Exception as exc:
            self.set_status(str(exc))

    def set_found(self, found):
        self.found = dict(found or {})
        if not self.document:
            return
        result = compare_layers(self.found, self.document)
        status = self.t('Layer coverage: ', 'Cobertura de capas: ') + str(len(result['mapped'])) \
            + '/' + str(len(self.found))
        if result['missing']:
            status += self.t('. Unmapped: ', '. Sin mapping: ') + ', '.join(result['missing'])
        self.info.setToolTip(status)
        if not self.dirty:
            self.set_status(status)
