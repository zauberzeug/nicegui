import importlib.util
from decimal import Decimal
from typing import Any

# pylint: disable=no-member
# meteorjson is a drop-in fork of orjson with fixes for orjson's unpatched vulnerabilities
import meteorjson as orjson
from fastapi.responses import JSONResponse

from .registry import find_converter

try:
    HAS_NUMPY = importlib.util.find_spec('numpy') is not None
except (ModuleNotFoundError, ValueError):
    HAS_NUMPY = False

ORJSON_OPTS = orjson.OPT_SERIALIZE_NUMPY | orjson.OPT_NON_STR_KEYS


def dumps(obj: Any,
          sort_keys: bool = False,
          separators: tuple[str, str] | None = None, *,
          indent: bool = False) -> str:
    """Serializes a Python object to a JSON-encoded string.

    By default, this function supports serializing NumPy arrays, which Python's json module does not.

    Uses package ``meteorjson`` (a fork of ``orjson``) internally.
    """
    # note that parameters `sort_keys` and `separators` are required by AsyncServer's
    # internal calls, which match Python's default `json.dumps` API.
    assert separators is None or separators == (',', ':'), \
        f'NiceGUI JSON serializer only supports Python\'s default JSON separators "," and ":", but got {separators} instead.'

    opts = ORJSON_OPTS

    # flag for sorting by object keys
    if sort_keys:
        opts |= orjson.OPT_SORT_KEYS

    # flag for pretty-printing with indentation
    if indent:
        opts |= orjson.OPT_INDENT_2

    return orjson.dumps(obj, option=opts, default=_orjson_converter).decode('utf-8')


def loads(value: str | bytes) -> Any:
    """Deserialize a JSON-encoded string or bytes to a corresponding Python object/value.

    Uses package ``meteorjson`` (a fork of ``orjson``) internally.
    """
    return orjson.loads(value)


def _orjson_converter(obj):
    """Custom serializer/converter, e.g. for NumPy arrays orjson does not support and registered custom types."""
    if converter := find_converter(obj):
        return converter(obj)
    if HAS_NUMPY:
        import numpy as np  # pylint: disable=import-outside-toplevel
        if isinstance(obj, np.ndarray):
            # orjson only serializes C-contiguous arrays natively, so slices and transposed arrays need a copy;
            # tolist() would turn their datetime64[ns] values into integers
            return obj.tolist() if obj.flags.c_contiguous else obj.copy(order='C')
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError(f'Object of type {obj.__class__.__name__} is not JSON serializable')


class NiceGUIJSONResponse(JSONResponse):
    """FastAPI response class to support our custom json serializer implementation.

    Uses package ``meteorjson`` (a fork of ``orjson``) internally.
    """

    def render(self, content: Any) -> bytes:
        return orjson.dumps(content, option=ORJSON_OPTS, default=_orjson_converter)
