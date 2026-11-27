"""Specialist tools catalog: one entry point per utility, not another workflow.

The main power switch solver lives in Device Analysis; these utilities are
available independently for verification and process/geometry inspection.
"""
from klayout.QtWidgets import QWidget, QVBoxLayout, QLabel, QPushButton, QGroupBox
from peoc_toolkit_navigation import MORE_TOOLS

TEXT = {
    'en': {
        'head': 'Specialist tools',
        'intro': 'Optional diagnostics and technology utilities. Main R_ON, FEM, EM, thermal and reporting actions are grouped under 4 · Device analysis → Power switch.',
        'geo': 'Technology & cross-section',
        'xs': 'XSection · Process cross-section',
        'xs_help': 'Use a technology-specific Ruby .xs process recipe. Requires the XSection Salt package.',
        'gen': 'Technology stack generator',
        'gen_help': 'Create educational .xs, 2.5D and JSON outputs. Generated .xs is not a validated foundry process.',
        'elec': 'Electrical diagnostics',
        'nets': 'Connectivity · Metal/via nets',
        'nets_help': 'Inspect interconnect nets, with no implicit transistor channel conduction.',
        'sheet': 'DC metal sheet solver',
        'sheet_help': 'Solve an isolated conducting sheet for V, J and resistance; not the complete device.',
    },
    'es': {
        'head': 'Herramientas especializadas',
        'intro': 'Utilidades opcionales. R_ON, FEM, EM, térmico e informes están en 4 · Análisis de dispositivos → Power switch.',
        'geo': 'Tecnología y secciones', 'xs': 'XSection · Sección del proceso',
        'xs_help': 'Usa una receta Ruby .xs específica del PDK. Requiere el paquete Salt XSection.',
        'gen': 'Generador de stack tecnológico',
        'gen_help': 'Crea .xs, 2.5D y JSON educativos. El .xs generado no es un proceso foundry validado.',
        'elec': 'Diagnósticos eléctricos', 'nets': 'Conectividad · Metales/vías',
        'nets_help': 'Inspecciona redes de interconexión, sin conducción implícita del canal MOS.',
        'sheet': 'Solver DC de lámina metálica',
        'sheet_help': 'Calcula V, J y resistencia de una lámina aislada; no del dispositivo completo.',
    },
    'nl': {
        'head': 'Gespecialiseerde hulpmiddelen',
        'intro': 'Optionele analyses. R_ON, FEM, EM, thermisch en rapporten staan onder 4 · Apparaatanalyse → Power switch.',
        'geo': 'Technologie en doorsnede', 'xs': 'XSection · Procesdoorsnede',
        'xs_help': 'Gebruik een PDK-specifiek Ruby .xs-recept. Vereist het XSection Salt-pakket.',
        'gen': 'Technologiestack-generator',
        'gen_help': 'Maakt educatieve .xs, 2.5D en JSON. Gegenereerde .xs is geen gevalideerd foundryproces.',
        'elec': 'Elektrische diagnostiek', 'nets': 'Connectiviteit · Metaal/via-netten',
        'nets_help': 'Inspecteert interconnectienetten, zonder impliciete MOS-kanaalgeleiding.',
        'sheet': 'DC-metaalplaat-solver',
        'sheet_help': 'Berekent V, J en weerstand van een geïsoleerde metaalplaat; niet van de hele component.',
    },
}


class ToolsUI:
    def __init__(self, parent, controller):
        self.host = controller
        self.tab = QWidget(parent)
        box = QVBoxLayout(self.tab)
        self.heading = QLabel(self.tab)
        box.addWidget(self.heading)
        self.intro = QLabel(self.tab)
        self.intro.setWordWrap(True)
        box.addWidget(self.intro)

        self.geometry = QGroupBox(self.tab)
        geo = QVBoxLayout(self.geometry)
        self.xsection = QPushButton(self.geometry)
        self.xsection_help = QLabel(self.geometry)
        self.xsection_help.setWordWrap(True)
        self.generator = QPushButton(self.geometry)
        self.generator_help = QLabel(self.geometry)
        self.generator_help.setWordWrap(True)
        for item in (self.xsection, self.xsection_help, self.generator, self.generator_help):
            geo.addWidget(item)
        box.addWidget(self.geometry)

        self.electrical = QGroupBox(self.tab)
        elec = QVBoxLayout(self.electrical)
        self.connectivity = QPushButton(self.electrical)
        self.connectivity_help = QLabel(self.electrical)
        self.connectivity_help.setWordWrap(True)
        self.sheet = QPushButton(self.electrical)
        self.sheet_help = QLabel(self.electrical)
        self.sheet_help.setWordWrap(True)
        for item in (self.connectivity, self.connectivity_help, self.sheet, self.sheet_help):
            elec.addWidget(item)
        box.addWidget(self.electrical)
        box.addStretch(1)

        self.xsection.clicked = lambda checked: self.host.navigate(MORE_TOOLS['xsection'])
        self.generator.clicked = lambda checked: self.host.open_tech_generator()
        self.connectivity.clicked = lambda checked: self.host.navigate(MORE_TOOLS['connectivity'])
        self.sheet.clicked = lambda checked: self.host.navigate(MORE_TOOLS['metal_sheet'])
        self.retranslate()

    def retranslate(self):
        t = TEXT.get(self.host.lang, TEXT['en'])
        mapping = (
            (self.heading, 'head'), (self.intro, 'intro'),
            (self.geometry, 'geo'), (self.xsection, 'xs'),
            (self.xsection_help, 'xs_help'), (self.generator, 'gen'),
            (self.generator_help, 'gen_help'), (self.electrical, 'elec'),
            (self.connectivity, 'nets'), (self.connectivity_help, 'nets_help'),
            (self.sheet, 'sheet'), (self.sheet_help, 'sheet_help'),
        )
        for widget, key in mapping:
            if widget in (self.geometry, self.electrical):
                widget.setTitle(t[key])
            else:
                widget.setText(t[key])
