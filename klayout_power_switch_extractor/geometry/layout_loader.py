"""GDSII / OASIS layout loading, cell hierarchy traversal, and cell querying."""
from __future__ import annotations
from dataclasses import dataclass, field
import fnmatch
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

try:
    import pya
except ImportError:
    try:
        import klayout.db as pya
    except ImportError:
        pya = None  # type: ignore


@dataclass
class LayoutMetadata:
    """Summary of a loaded GDSII/OASIS layout."""
    file_path: str
    dbu: float
    top_cell_name: Optional[str]
    total_cells: int
    cell_names: List[str]
    layers: Dict[str, str] = field(default_factory=dict)


class LayoutLoader:
    """Manages loading and inspecting layout databases via KLayout pya API."""

    def __init__(
        self,
        file_path_or_layout: Optional[Union[Path, str, Any]] = None,
        layout: Optional[Any] = None,
    ):
        if pya is None:
            raise RuntimeError("KLayout module ('pya' or 'klayout.db') is not available.")
        if layout is not None:
            self.layout = layout
            self.file_path = None
        elif file_path_or_layout is not None and hasattr(file_path_or_layout, "each_cell"):
            self.layout = file_path_or_layout
            self.file_path = None
        elif file_path_or_layout is not None:
            self.layout = pya.Layout()
            self.file_path = None
            self.load(file_path_or_layout)
        else:
            self.layout = pya.Layout()
            self.file_path = None

    @classmethod
    def from_active_view(cls) -> Optional[LayoutLoader]:
        """Attempt to retrieve the currently active layout and cellview from KLayout MainWindow."""
        if pya is None or not hasattr(pya, "Application"):
            return None
        try:
            app = pya.Application.instance()
            if not app:
                return None
            main_win = getattr(app, "main_window", None)
            if not callable(main_win):
                return None
            win = main_win()
            if not win:
                return None
            view = getattr(win, "current_view", None)
            if not callable(view):
                return None
            v = view()
            if not v:
                return None
            cv = getattr(v, "active_cellview", None)
            if not callable(cv):
                return None
            cellview = cv()
            if not cellview or not getattr(cellview, "is_valid", lambda: False)():
                return None
            layout = cellview.layout()
            loader = cls(layout=layout)
            filename = getattr(cellview, "filename", lambda: None)()
            if filename:
                loader.file_path = Path(filename)
            return loader
        except Exception:
            return None

    def load(self, file_path: Path | str) -> LayoutMetadata:
        """Load a layout file (GDSII, OASIS) into memory."""
        path = Path(file_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Layout file does not exist: {path}")

        self.layout = pya.Layout()
        self.layout.read(str(path))
        self.file_path = path

        return self.metadata()

    @property
    def dbu(self) -> float:
        """Database unit in micrometers."""
        return float(self.layout.dbu)

    def metadata(self) -> LayoutMetadata:
        """Extract high-level layout metadata."""
        top = self.layout.top_cell()
        cell_names = [c.name for c in self.layout.each_cell()]
        
        layers: Dict[str, str] = {}
        for idx in self.layout.layer_indexes():
            info = self.layout.get_info(idx)
            layer_str = f"{int(info.layer)}/{int(info.datatype)}"
            layers[layer_str] = str(info.name or "").strip() or f"Layer {layer_str}"

        return LayoutMetadata(
            file_path=str(self.file_path) if self.file_path else "",
            dbu=self.dbu,
            top_cell_name=top.name if top else None,
            total_cells=self.layout.cells(),
            cell_names=cell_names,
            layers=layers,
        )

    def get_cell(self, cell_name: Optional[str] = None) -> pya.Cell:
        """Retrieve a cell handle by name, or the top cell if name is omitted."""
        if cell_name is None:
            top = self.layout.top_cell()
            if top is None:
                raise ValueError("Layout has no top cell defined.")
            return top
        cell = self.layout.cell(cell_name)
        if cell is None:
            raise KeyError(f"Cell '{cell_name}' not found in layout.")
        return cell

    def find_cells(self, pattern: str) -> List[str]:
        """Find cell names matching a wildcard pattern (e.g. '*nmos*', '*switch*')."""
        return [c.name for c in self.layout.each_cell() if fnmatch.fnmatch(c.name.lower(), pattern.lower())]

    def get_region(self, cell: pya.Cell, layer: int, datatype: int, recursive: bool = True) -> pya.Region:
        """Extract a pya.Region of shapes on a specific layer/datatype."""
        layer_idx = self.layout.find_layer(layer, datatype)
        if layer_idx is None:
            return pya.Region()
        if recursive:
            return pya.Region(cell.begin_shapes_rec(layer_idx))
        return pya.Region(cell.shapes(layer_idx))
