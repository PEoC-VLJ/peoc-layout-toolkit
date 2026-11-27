"""KLayout UI menu installation and action dispatching with headless safety."""
from __future__ import annotations
import logging
from typing import Any, Callable, List, Optional

logger = logging.getLogger(__name__)

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore


class PluginMenuManager:
    """Manages addition and removal of plugin menu entries in the KLayout MainWindow."""

    def __init__(self, menu_title: str = "Power Switch RON Extractor"):
        self.menu_title = menu_title
        self.registered_actions: List[str] = []
        self._action_handles: List[Any] = []

    def install_menu(self, on_extract_ron: Optional[Callable[[], None]] = None, force: bool = False) -> bool:
        """Register the plugin menu under KLayout's 'Tools' or top-level bar.

        Menu placement is owned exclusively by the static PEoC_Layout_Toolkit.lym macro.
        Dynamic runtime menu injection is permanently disabled under all circumstances
        (even if force=True) to guarantee zero menu duplication and zero toolbar clutter.
        """
        logger.info("Menu installation disabled: menu placement is owned exclusively by PEoC_Layout_Toolkit.lym.")
        return False

    def remove_menu(self) -> bool:
        """Remove previously installed menu entries."""
        if pya is None or not hasattr(pya, "Application"):
            return False

        try:
            app = pya.Application.instance()
            if not app or not hasattr(app, "main_window"):
                return False
            win = app.main_window()
            if not win or not hasattr(win, "menu"):
                return False
            m = win.menu()
            if not m or not hasattr(m, "delete_item"):
                return False

            for menu_path in list(self.registered_actions):
                if hasattr(m, "is_valid") and m.is_valid(menu_path):
                    m.delete_item(menu_path)

            self.registered_actions.clear()
            self._action_handles.clear()
            return True
        except Exception as exc:
            logger.warning(f"Failed to remove menu from KLayout GUI: {exc}")
            return False
