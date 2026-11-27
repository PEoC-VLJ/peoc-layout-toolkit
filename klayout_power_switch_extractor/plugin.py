"""Main plugin entry point and lifecycle manager for KLayout."""
from __future__ import annotations
import logging
import sys
from pathlib import Path
from typing import Any, Optional

# Add project root to sys.path if not present
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from klayout_power_switch_extractor.geometry.layout_loader import LayoutLoader
from klayout_power_switch_extractor.resistance.pipeline import PowerSwitchPipeline
from klayout_power_switch_extractor.ui.menu import PluginMenuManager
from klayout_power_switch_extractor.ui.dialogs import PowerSwitchExtractionDialog

logger = logging.getLogger(__name__)


class PowerSwitchExtractorPlugin:
    """Central lifecycle coordinator for the KLayout power switch extractor plugin."""

    def __init__(self):
        self.menu_manager = PluginMenuManager()
        self.dialog: PowerSwitchExtractionDialog | None = None
        self.pipeline: PowerSwitchPipeline = PowerSwitchPipeline()

    def initialize(self, force: bool = False) -> None:
        """Register menus, load profile manager, and prepare UI hooks.
        
        Menu registration is deferred to PEoC_Layout_Toolkit.lym unless explicitly forced.
        """
        logger.info("Initializing klayout-power-switch-extractor plugin...")
        self.menu_manager.install_menu(on_extract_ron=self.open_extractor_dialog, force=force)

    def shutdown(self) -> None:
        """Clean up registered menus and close open dialogs."""
        if self.dialog:
            self.dialog.close()
            self.dialog = None
        self.menu_manager.remove_menu()

    def open_extractor_dialog(
        self, layout_input: Optional[Any] = None
    ) -> PowerSwitchExtractionDialog:
        """Open the interactive power switch extraction inspector."""
        if self.dialog is None:
            self.dialog = PowerSwitchExtractionDialog(layout_input=layout_input)
        elif layout_input is not None:
            self.dialog.set_layout(layout_input)
        self.dialog.show()
        return self.dialog

    def extract_active_switch(self, **kwargs) -> Any:
        """Convenience method to execute extraction on the currently active layout."""
        loader = LayoutLoader.from_active_view()
        if not loader:
            raise RuntimeError("No active layout view found in KLayout MainWindow.")
        return self.pipeline.run(layout_input=loader, **kwargs)


# Global plugin singleton
_plugin_instance: PowerSwitchExtractorPlugin | None = None


def get_plugin() -> PowerSwitchExtractorPlugin:
    global _plugin_instance
    if _plugin_instance is None:
        _plugin_instance = PowerSwitchExtractorPlugin()
    return _plugin_instance



