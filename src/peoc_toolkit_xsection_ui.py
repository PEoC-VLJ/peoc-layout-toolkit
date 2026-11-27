"""KLayout Qt5 XSection companion. No direct plugin execution on unsafe callbacks."""
from pathlib import Path
from klayout.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QPushButton,QLabel,
    QLineEdit,QPlainTextEdit,QFileDialog)
from peoc_toolkit_xsection import detect_package, validate_recipe, fetch_ihp_files, project_root, UPSTREAM
from peoc_toolkit_qtcompat import qt_str

class XSectionUI:
    def __init__(self,parent):
        self.widget=QWidget(parent)
        self.lang='en'
        box=QVBoxLayout(self.widget)
        self.intro=QLabel(self.widget);self.intro.setWordWrap(True);box.addWidget(self.intro)
        self.detect=QPushButton(self.widget);box.addWidget(self.detect)
        row=QHBoxLayout();self.recipe=QLineEdit(self.widget);self.recipe_browse=QPushButton(self.widget)
        row.addWidget(self.recipe);row.addWidget(self.recipe_browse);box.addLayout(row)
        row2=QHBoxLayout();self.layer_style=QLineEdit(self.widget);self.layer_browse=QPushButton(self.widget)
        row2.addWidget(self.layer_style);row2.addWidget(self.layer_browse);box.addLayout(row2)
        self.fetch=QPushButton(self.widget);box.addWidget(self.fetch)
        self.procedure=QPlainTextEdit(self.widget);self.procedure.setReadOnly(True);box.addWidget(self.procedure)
        self.status=QLabel(self.widget);self.status.setWordWrap(True);box.addWidget(self.status)
        self.detect.clicked=lambda checked:self.check()
        self.recipe_browse.clicked=lambda checked:self.browse_recipe()
        self.layer_browse.clicked=lambda checked:self.browse_layers()
        self.fetch.clicked=lambda checked:self.fetch_ihp()
        self.retranslate('en');self.check()

    def tr(self,en,es,nl):return {'en':en,'es':es,'nl':nl}.get(self.lang,en)
    def retranslate(self,lang='en'):
        self.lang=lang
        self.intro.setText(self.tr(
            'True cross-section via the external XSection Salt package. Requires a technology-specific process recipe (.xs) and a ruler in KLayout. IHP upstream recipe covers BEOL + MIM only, NOT active transistor physics.',
            'Corte transversal real mediante XSection (Salt). Requiere una receta del proceso (.xs) y una regla en KLayout. La receta IHP solo cubre BEOL + MIM, NO el interior de transistores.',
            'Echte dwarsdoorsnede via de XSection Salt-extensie. Vereist een procesrecept (.xs) en een meetlijn in KLayout. Het IHP-recept omvat alleen BEOL + MIM, GEEN actieve transistoren.'))
        self.detect.setText(self.tr('Check XSection installation','Comprobar XSection','XSection-installatie controleren'))
        self.recipe.setPlaceholderText(self.tr('Select .xs process script','Seleccionar receta .xs','Kies .xs-procesbestand'))
        self.recipe_browse.setText(self.tr('Choose .xs','Elegir .xs','Kies .xs'))
        self.layer_style.setPlaceholderText(self.tr('Optional .lyp result colors','Opcional .lyp para colores','Optioneel .lyp voor kleuren'))
        self.layer_browse.setText(self.tr('Choose .lyp','Elegir .lyp','Kies .lyp'))
        self.fetch.setText(self.tr('Download official IHP BEOL recipe and colors (on demand)',
                                    'Descargar receta IHP BEOL y colores oficiales (bajo demanda)',
                                    'Officieel IHP BEOL-recept en kleuren ophalen (op verzoek)'))
        self.procedure.setPlainText(self.tr(
            'PROCEDURE\n1. Install package using KLayout: Tools > Manage Packages > xsection > Apply. Restart KLayout.\n2. Choose the .xs recipe above (or explicitly download the upstream IHP files).\n3. Return to the layout. Draw a Ruler across the desired region.\n4. Use Tools > XSection Scripts > Run Script and choose the .xs file.\n5. In the generated XSECTION tab, load the .lyp layer properties if needed.\n\nFor GF180MCU or other PDKs, a different VALIDATED .xs process recipe is required; do not reuse the IHP recipe.',
            'PROCEDIMIENTO\n1. Instala Tools > Manage Packages > xsection > Apply. Reinicia KLayout.\n2. Elige la receta .xs (o descarga los archivos oficiales IHP bajo demanda).\n3. Regresa al layout y dibuja una Ruler sobre la zona deseada.\n4. Tools > XSection Scripts > Run Script y selecciona el .xs.\n5. En la pestaña XSECTION, carga el .lyp si hace falta.\n\nPara GF180MCU u otro PDK se requiere otra receta .xs VALIDADA; no reutilices la de IHP.',
            'STAPPEN\n1. Installeer Tools > Manage Packages > xsection > Apply. Herstart KLayout.\n2. Kies het .xs-recept (of download IHP-bronbestanden op verzoek).\n3. Teken een Ruler over de gewenste doorsnede.\n4. Tools > XSection Scripts > Run Script en kies het .xs-bestand.\n5. Laad eventueel de .lyp-kleuren in XSECTION.\n\nVoor GF180MCU is een ander GEVALIDEERD recept nodig; gebruik het IHP-recept niet.'))

    @staticmethod
    def choose(parent,caption,pattern):
        value=QFileDialog.getOpenFileName(parent,caption,str(Path.home()),pattern)
        return str(value[0] if isinstance(value,(list,tuple)) else value)
    def browse_recipe(self):
        s=self.choose(self.widget,'Select XSection recipe','XSection (*.xs)')
        if s:self.recipe.setText(s)
        self.check()
    def browse_layers(self):
        s=self.choose(self.widget,'Select layer properties','KLayout Layer Properties (*.lyp)')
        if s:self.layer_style.setText(s)
        self.check()
    def check(self):
        hits=detect_package()
        path = qt_str(self.recipe, 'text')
        problem=validate_recipe(path)
        if hits:
            head='XSection package files detected (not proof of successful load): '+hits[0]
        else:
            head='XSection not detected. Install it in Tools > Manage Packages, then restart KLayout.'
        self.status.setText(head+'\n'+('Process script: '+path if not problem else problem))
    def fetch_ihp(self):
        try:
            out=fetch_ihp_files(project_root()/'peoc_toolkit'/'xsection'/'ihp_sg13g2')
            self.recipe.setText(str(out['ihp_xs']))
            self.layer_style.setText(str(out['ihp_lyp']))
            self.check()
            self.status.setText('Official upstream files saved (NOT executed). Draw a ruler and run the .xs from Tools > XSection Scripts.')
        except Exception as exc:
            self.status.setText('Download failed: '+str(exc)+'\nManual source: '+UPSTREAM['ihp_xs']+'\n'+UPSTREAM['ihp_lyp'])

    def open_generator(self):
        try:
            from klayout_power_switch_extractor.ui.dialogs import TechnologyStackGeneratorDialog
            if getattr(self, "_generator_dialog", None) is None:
                self._generator_dialog = TechnologyStackGeneratorDialog(parent=self.widget)
            self._generator_dialog.show()
        except Exception as exc:
            self.status.setText('Error opening stack generator: ' + str(exc))
