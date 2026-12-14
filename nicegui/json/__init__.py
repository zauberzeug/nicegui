"""
Custom json module. Provides dumps and loads implementations
wrapping the meteorjson package, a fork of orjson. If the meteorjson package is not available,
the standard Python json module is used.

This custom module is required in order to override the json-module used
in socketio.AsyncServer, which expects a module as parameter
to override Python's default json module.
"""

from .registry import register_type

try:
    from .orjson_wrapper import NiceGUIJSONResponse, dumps, loads
except ImportError:
    from .builtin_wrapper import NiceGUIJSONResponse, dumps, loads  # type: ignore[assignment]


__all__ = [
    'NiceGUIJSONResponse',
    'dumps',
    'loads',
    'register_type',
]
