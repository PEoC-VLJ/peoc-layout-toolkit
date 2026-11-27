"""Qt compatibility utilities for KLayout Python (pya) and desktop PyQt/PySide bindings.

In KLayout 0.30.x C++ Python bindings, properties like QTableWidget.rowCount,
QTableWidget.currentRow, QComboBox.count, and QComboBox.currentIndex can be exposed
directly as integer properties, whereas standard desktop PyQt/PySide exposes them
as callable methods. Calling an integer property like `table.rowCount()` causes
`TypeError: 'int' object is not callable`.

This module provides universal, robust accessors that dynamically inspect and
safely evaluate properties across all environments.
"""
from __future__ import annotations
from typing import Any


def qt_get(widget: Any, attr_name: str, default: Any = None) -> Any:
    """Safely retrieve a Qt property value across method and direct property bindings.

    Handles:
    - Callable getters: e.g. widget.count() -> int, widget.text() -> str
    - Direct properties: e.g. widget.count -> int, widget.rowCount -> int
    - Missing attributes or None widgets: returns default
    - Objects that raise TypeError when invoked with 0 arguments: returns raw object
    """
    if widget is None or not hasattr(widget, attr_name):
        return default
    val = getattr(widget, attr_name)
    if callable(val):
        try:
            return val()
        except TypeError:
            return val
    return val


def qt_str(widget: Any, attr_name: str = "text", default: str = "") -> str:
    """Safely retrieve a text/string property from a Qt widget (QLineEdit, QLabel, QPlainTextEdit, etc.)."""
    if widget is None:
        return default
    if hasattr(widget, attr_name):
        val = qt_get(widget, attr_name, default)
        return str(val) if val is not None else default
    if attr_name == "text" and hasattr(widget, "toPlainText"):
        val = qt_get(widget, "toPlainText", default)
        return str(val) if val is not None else default
    if attr_name == "toPlainText" and hasattr(widget, "text"):
        val = qt_get(widget, "text", default)
        return str(val) if val is not None else default
    return default


def qt_int(widget: Any, attr_name: str, default: int = 0) -> int:
    """Safely retrieve an integer property (count, rowCount, currentIndex, etc.)."""
    val = qt_get(widget, attr_name, default)
    try:
        return int(val)
    except (ValueError, TypeError):
        return default


def qt_float(widget: Any, attr_name: str = "text", default: float = 0.0) -> float:
    """Safely retrieve a float property from a Qt widget."""
    val = qt_get(widget, attr_name, default)
    try:
        return float(val)
    except (ValueError, TypeError):
        return default


def qt_bool(widget: Any, attr_name: str = "isChecked", default: bool = False) -> bool:
    """Safely retrieve a boolean property (isChecked, checked, isVisible, etc.)."""
    if widget is None:
        return default
    if hasattr(widget, attr_name):
        val = qt_get(widget, attr_name, default)
        return bool(val) if val is not None else default
    if attr_name == "isChecked" and hasattr(widget, "checked"):
        val = qt_get(widget, "checked", default)
        return bool(val) if val is not None else default
    if attr_name == "checked" and hasattr(widget, "isChecked"):
        val = qt_get(widget, "isChecked", default)
        return bool(val) if val is not None else default
    return default


def qt_item_text(widget: Any, index: int, default: str = "") -> str:
    """Safely retrieve item text by index from a QComboBox or QListWidget."""
    if widget is None:
        return default
    try:
        fn = getattr(widget, "itemText", None)
        if callable(fn):
            return str(fn(index))
        items = getattr(widget, "items", None)
        if items and 0 <= index < len(items):
            return str(items[index])
    except Exception:
        pass
    return default
