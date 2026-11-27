"""Paste/run this in KLayout 0.30.x Python Macro Development console.
No layout changes. Diagnose requirements before using advanced solvers.
"""
import sys
print('PEoC embedded-runtime compatibility check')
print('Python:',sys.version.split()[0])
for module in ['klayout.lay','klayout.QtWidgets','numpy','scipy',
               'peoc_toolkit_app', 'klayout_power_switch_extractor']:
    try:
        import importlib
        package=importlib.import_module(module)
        print('[OK] ',module, getattr(package,'__version__',''))
    except Exception as exc:
        print('[MISSING/ERROR]',module,str(exc))
try:
    import klayout.lay as lay
    window=lay.Application.instance().main_window()
    print('KLayout main window:', bool(window))
except Exception as exc:
    print('KLayout GUI check:',type(exc).__name__,exc)
print('XSection install: Tools > Manage Packages > xsection')
print('NOTE: package existence does NOT confirm that XSection scripts run.')
