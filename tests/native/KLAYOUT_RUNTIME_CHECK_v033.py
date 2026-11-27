"""v0.3.3 runtime check, adapted for the v0.4.0.dev1 port/passive workflow.

Run as a Python macro inside KLayout 0.30.12. Read-only: no GDS writes,
profile modifications, dependency installation or electrical solves.
"""
def run():
    import sys
    import importlib
    import pya
    from klayout_power_switch_extractor import __version__
    from klayout_power_switch_extractor.geometry.terminal_ports import prop
    from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog
    print('PEoC version:', __version__, 'Embedded Python:', sys.version)
    app=prop(pya.Application,'instance')
    mw=prop(app,'main_window');view=prop(mw,'current_view')
    print('Active KLayout view:',bool(view))
    print('Qt graphics:',all(hasattr(pya,k) for k in ('QGraphicsScene','QGraphicsView','QPolygonF','QSplitter','QScrollArea')))
    print('Selected objects:',len(prop(view,'object_selection') or []) if view else 'no view')
    for name in ('numpy','scipy'):
        try:
            module=importlib.import_module(name)
            print(name, module.__version__)
        except Exception as exc:
            print(name,'UNAVAILABLE / ABI ERROR:',exc)
    print('Inspector import:',PowerSwitchExtractionDialog.__name__)
    print('Manual checks: capture multiple D/S shapes, inspect shared-scale previews,')
    print('check selected metal nets, then Solve passive D/S with a resolvable mesh target.')
    print('Change cellviews/profile/layout and verify stale ports/results are refused.')
    print('MOS R_ON remains unavailable. See docs/NATIVE_MATRIX_040dev1.md.')


if __name__ == '__main__':
    run()
