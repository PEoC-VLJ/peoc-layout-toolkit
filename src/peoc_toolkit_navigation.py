"""UI navigation contract (no Qt dependency).

The visible sidebar is a workflow, not a list of implementation modules.
Indices refer to stable internal QTabWidget pages in peoc_toolkit_app.py.
Hidden specialist pages are reached through More tools, preserving the modules.
"""

MAIN_NAV = (
    ('nav_guide', 0),
    ('nav_profiles', 2),
    ('nav_stack', 1),
    ('nav_device', 8),
    ('nav_tools', 4),
    ('nav_dependencies', 5),
    ('nav_about', 6),
)

MORE_TOOLS = {
    'xsection': 9,
    'connectivity': 3,
    'metal_sheet': 7,
    'tech_stack_generator': None,  # modal specialist dialog
}

DEVICE_MODES = ('power_switch', 'single_mosfet_legacy')


def validate_navigation():
    """Fail immediately if routing accidentally duplicates an entry."""
    indices = [n for _, n in MAIN_NAV]
    assert len(indices) == len(set(indices))
    assert 8 in indices and 9 not in indices
    assert all(item not in indices for item in (3, 7))
    assert MORE_TOOLS['xsection'] == 9
    assert MORE_TOOLS['connectivity'] == 3
    assert MORE_TOOLS['metal_sheet'] == 7
    return True
