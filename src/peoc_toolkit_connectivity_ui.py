"""Qt controls for explicit interconnect rules and coordinate probes.

Qt components are constructed by the host app; extraction is manual, not run by the
live watcher. This avoids heavy L2N operations during editing.
"""
import json
from pathlib import Path

from klayout.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QPlainTextEdit
from peoc_toolkit_connectivity import (
    gf180_rules, starter_rules, validate_rules, parse_probes, extract_connectivity,
    result_to_text, rules_to_json,
)


class ConnectivityUI:
    def __init__(self, parent, controller):
        self.host = controller
        self.tab = QWidget(parent)
        box = QVBoxLayout(self.tab)
        self.explain = QLabel(self.tab)
        self.explain.setWordWrap(True)
        box.addWidget(self.explain)

        self.rule_label = QLabel(self.tab)
        box.addWidget(self.rule_label)
        self.rules = QPlainTextEdit(self.tab)
        self.rules.setMaximumHeight(165)
        box.addWidget(self.rules)
        actions = QHBoxLayout()
        self.reload_button = QPushButton(self.tab)
        self.save_button = QPushButton(self.tab)
        actions.addWidget(self.reload_button)
        actions.addWidget(self.save_button)
        box.addLayout(actions)

        self.probe_label = QLabel(self.tab)
        self.probe_label.setWordWrap(True)
        box.addWidget(self.probe_label)
        self.probes = QPlainTextEdit(self.tab)
        self.probes.setMaximumHeight(83)
        self.probes.setPlainText('# NAME LAYER/DATATYPE X_um Y_um\n# D 34/0 1.0 2.0\n# S 34/0 5.0 2.0')
        box.addWidget(self.probes)
        action2 = QHBoxLayout()
        self.analyze_button = QPushButton(self.tab)
        self.export_button = QPushButton(self.tab)
        action2.addWidget(self.analyze_button)
        action2.addWidget(self.export_button)
        box.addLayout(action2)
        self.result = QPlainTextEdit(self.tab)
        self.result.setReadOnly(True)
        box.addWidget(self.result)
        self.report = None
        self.active_key = None
        self.buffers = {}
        self.report_key = None

        # KLayout's Qt wrapper uses callback-property signals, not .connect().
        self.reload_button.clicked = lambda checked: self.reload_rules(force=True)
        self.save_button.clicked = lambda checked: self.save_rules()
        self.analyze_button.clicked = lambda checked: self.analyze()
        self.export_button.clicked = lambda checked: self.export()

    def t(self, key, **kwargs):
        return self.host.t(key, **kwargs)

    def _path(self, key):
        # ProfileStore.path validates key; share same trusted profile slug policy.
        self.host.store.path(key)
        return self.host.STATE_DIR / 'connectivity_rules' / (key + '.json')

    def reload_rules(self, force=False):
        key = self.host.profile_manager.key
        if key == self.active_key and not force:
            return
        if self.active_key is not None:
            self.buffers[self.active_key] = self.rules.toPlainText()
        self.active_key = key
        path = self._path(key)
        if not force and key in self.buffers:
            text = self.buffers[key]
        elif path.exists():
            text = path.read_text(encoding='utf-8')
        else:
            technology = str(self.host.store.load(key).get('technology', '')).upper()
            starter = starter_rules(technology)
            if starter:
                text = rules_to_json(starter)
            else:
                # Do not automatically interpret arbitrary technologies as GF180.
                text = rules_to_json({
                    'schema':1, 'name':'USER MAPPING REQUIRED', 'technology':technology,
                    'conductors':['1/0'], 'bridges':[],
                    'notes':['PLACEHOLDER 1/0 - replace with real technology conductor layer IDs before analysis.'],
                })
        self.rules.setPlainText(text)
        self.report = None
        self.report_key = None
        self.result.setPlainText(self.t('conn_ready'))

    def save_rules(self):
        try:
            key = self.host.profile_manager.key
            rules = validate_rules(json.loads(self.rules.toPlainText()))
            target = self._path(key)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                backup = target.with_suffix('.json.bak')
                backup.write_text(target.read_text(encoding='utf-8'), encoding='utf-8')
            temp = target.with_suffix('.json.tmp')
            temp.write_text(rules_to_json(rules), encoding='utf-8')
            temp.replace(target)
            self.buffers[key] = rules_to_json(rules)
            self.result.setPlainText(self.t('conn_saved', path=str(target)))
        except Exception as exc:
            self.result.setPlainText(self.t('conn_error', error=exc))

    def analyze(self):
        try:
            import klayout.db as db
            rules = validate_rules(json.loads(self.rules.toPlainText()))
            probes = parse_probes(self.probes.toPlainText())
            if rules.get('name') == 'USER MAPPING REQUIRED':
                raise ValueError('Replace placeholder conductor IDs before analysis.')
            context = self.host.active_context()
            if context is None:
                raise ValueError(self.t('no_cell'))
            layout, cell = context
            from peoc_toolkit_core import discover_layers
            found = discover_layers(layout, cell)
            if len(probes) == 0:
                # Status-only extraction useful even before the user chooses probes.
                pass
            self.report = extract_connectivity(db, layout, cell, found, rules, probes)
            self.report_key = self.host.profile_manager.key
            self.result.setPlainText(result_to_text(self.report, self.host.lang))
        except Exception as exc:
            self.report = None
            self.result.setPlainText(self.t('conn_error', error=exc))

    def export(self):
        if self.report is None:
            self.result.setPlainText(self.t('conn_no_report'))
            return
        try:
            directory = self.host.STATE_DIR / 'reports'
            directory.mkdir(parents=True, exist_ok=True)
            target = directory / 'PEoC_last_connectivity.json'
            tmp = target.with_suffix('.json.tmp')
            tmp.write_text(json.dumps(self.report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
            tmp.replace(target)
            self.result.setPlainText(result_to_text(self.report, self.host.lang)
                                     + '\n\n' + self.t('conn_exported', path=str(target)))
        except Exception as exc:
            self.result.setPlainText(self.t('conn_error', error=exc))

    def retranslate(self):
        self.explain.setText(self.t('conn_explain'))
        self.rule_label.setText(self.t('conn_rules'))
        self.reload_button.setText(self.t('conn_reload'))
        self.save_button.setText(self.t('conn_save'))
        self.probe_label.setText(self.t('conn_probe'))
        self.analyze_button.setText(self.t('conn_analyze'))
        self.export_button.setText(self.t('conn_export'))
        if self.report is not None:
            self.result.setPlainText(result_to_text(self.report, self.host.lang))
