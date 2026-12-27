import importlib.util
import json
import math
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
    if indent:
        # like meteorjson, indenting puts a space after the colon
        separators = (',', ': ')
    elif separators is None:
        separators = (',', ':')
    encoder = NiceGUIJSONEncoder(
        sort_keys=sort_keys,
        separators=separators,
        indent=2 if indent else None,
        allow_nan=False,
        ensure_ascii=False)
    try:
        return encoder.encode(obj)
    except (TypeError, ValueError):
        # non-finite numbers and special dictionary keys never reach `default`,
        # so replace them and try again, which spares ordinary data the extra pass
        return encoder.encode(_sanitize(obj, encoder, sort_keys=sort_keys))


def _sanitize(obj: Any, encoder: json.JSONEncoder, *, sort_keys: bool = False) -> Any:
    """Replace non-finite numbers and convert dictionary keys to match the output of meteorjson."""
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {_sanitize_key(key, encoder, sort_keys=sort_keys): _sanitize(value, encoder, sort_keys=sort_keys)
                for key, value in obj.items()}
    if isinstance(obj, (list, tuple)):
        return tuple(_sanitize(item, encoder, sort_keys=sort_keys) for item in obj)
    if obj is None or isinstance(obj, (str, int)):
        return obj
    return _sanitize(encoder.default(obj), encoder, sort_keys=sort_keys)


def _sanitize_key(key: Any, encoder: json.JSONEncoder, *, sort_keys: bool) -> Any:
    """Convert a dictionary key like _sanitize, as its JSON string when sorting.

    Sorting compares the raw keys, so a dict mixing string keys with int, bool,
    None or float keys crashes the encoder, while meteorjson sorts the
    serialized keys. Converting every key to that string first makes the
    encoder sort the same strings meteorjson does.
    """
    key = _sanitize(key, encoder, sort_keys=sort_keys)
    if not sort_keys or isinstance(key, str):
        return key
    if key is None:
        return 'null'
    if isinstance(key, bool):
        return 'true' if key else 'false'
    if isinstance(key, float):
        # meteorjson writes exponents without a leading zero, like 1e-7 instead of 1e-07
        mantissa, _, exponent = repr(key).partition('e')
        return f'{mantissa}e{int(exponent)}' if exponent else mantissa
    if isinstance(key, int):
        return repr(key)
    return key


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
            if isinstance(o, (np.datetime64, np.ndarray)):
                # like meteorjson, write any unit as a datetime with microseconds,
                # because tolist() alone yields a date for days and an integer for nanoseconds
                return (o.astype('datetime64[us]') if o.dtype.kind == 'M' else o).tolist()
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
