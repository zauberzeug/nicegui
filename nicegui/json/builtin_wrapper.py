import importlib.util
import json
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

from fastapi.responses import JSONResponse

from .registry import find_converter

try:
    HAS_NUMPY = importlib.util.find_spec('numpy') is not None
except (ModuleNotFoundError, ValueError):
    HAS_NUMPY = False


def dumps(obj: Any,
          sort_keys: bool = False,
          separators: tuple[str, str] | None = None, *,
          indent: bool = False) -> str:
    """Serializes a Python object to a JSON-encoded string.

    This implementation uses Python's default json module, but extends it in order to support NumPy arrays.
    """
    if separators is None:
        separators = (',', ':')
    return json.dumps(
        obj,
        sort_keys=sort_keys,
        separators=separators,
        indent=2 if indent else None,
        allow_nan=False,
        ensure_ascii=False,
        cls=NiceGUIJSONEncoder)


def loads(value: str | bytes) -> Any:
    """Deserialize a JSON-encoded string or bytes to a corresponding Python object/value.

    Uses Python's default json module internally.
    """
    return json.loads(value)


class NiceGUIJSONResponse(JSONResponse):
    """FastAPI response class to support our custom JSON serializer implementation."""

    def render(self, content: Any) -> bytes:
        return dumps(content).encode('utf-8')


class NiceGUIJSONEncoder(json.JSONEncoder):
    """Special JSON encoder that supports common Python types, NumPy arrays and registered custom types."""

    def default(self, o):
        if converter := find_converter(o):
            return converter(o)
        if HAS_NUMPY:
            import numpy as np  # pylint: disable=import-outside-toplevel
            if isinstance(o, np.bool_):
                return bool(o)
            if isinstance(o, np.integer):
                return int(o)
            if isinstance(o, np.floating):
                return float(o)
            if isinstance(o, np.datetime64):
                # meteorjson writes datetime64 as a datetime, so convert via
                # microseconds (its finest unit) instead of tolist(), which
                # gives a date for day units and an int for nanoseconds
                converted = o.astype('datetime64[us]').tolist()
                return converted.isoformat() if converted is not None else None
            if isinstance(o, np.ndarray):
                if o.dtype.kind == 'M':
                    return o.astype('datetime64[us]').tolist()
                return o.tolist()
        if isinstance(o, (datetime, date, time)):
            return o.isoformat()
        if isinstance(o, UUID):
            return str(o)
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, Enum):
            return o.value
        if is_dataclass(o) and not isinstance(o, type):
            # like meteorjson, skip fields with a leading underscore
            return {field.name: getattr(o, field.name) for field in fields(o) if not field.name.startswith('_')}
        return json.JSONEncoder.default(self, o)
