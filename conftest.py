"""
Root conftest.py — must run before any test file imports main.py.

main.py initialises the PySimpleGUI window and (previously) called
start_polling() at module level, so we stub out the entire library
before the import happens.  The stub makes window.read() return a
'Cancel' event so start_polling() exits immediately if it is ever
entered during the test session.
"""
import sys
from unittest.mock import MagicMock

_mock_sg = MagicMock()
_mock_sg.Window.return_value.read.return_value = ("Cancel", {})
sys.modules["PySimpleGUI"] = _mock_sg
