import os

from .dataframes import pandas_to_records, polars_to_records
from .elements import require_top_level_layout
from .files import hash_file_path, is_file, unlink_with_retry, unlink_with_retry_async
from .functions import (
    NoImplicitAwait,
    await_with_context,
    clamp,
    expects_arguments,
    is_coroutine_function,
    normalize_lifecycle_handler,
    should_await,
)
from .network import find_free_port, format_url, get_forwarded_prefix, is_port_open, loopback_host, schedule_browser
from .strings import camel_to_title_case, event_type_to_camel_case, kebab_to_camel_case, remove_indentation
from .warnings import warn_once

__all__ = [
    'NoImplicitAwait',
    'await_with_context',
    'camel_to_title_case',
    'clamp',
    'event_type_to_camel_case',
    'expects_arguments',
    'find_free_port',
    'format_url',
    'get_forwarded_prefix',
    'hash_file_path',
    'is_coroutine_function',
    'is_file',
    'is_port_open',
    'is_pytest',
    'is_user_simulation',
    'kebab_to_camel_case',
    'loopback_host',
    'normalize_lifecycle_handler',
    'pandas_to_records',
    'polars_to_records',
    'remove_indentation',
    'require_top_level_layout',
    'schedule_browser',
    'should_await',
    'unlink_with_retry',
    'unlink_with_retry_async',
    'warn_once',
]


def is_pytest() -> bool:
    """Check if the code is running in pytest."""
    return 'PYTEST_CURRENT_TEST' in os.environ


def is_user_simulation() -> bool:
    """Check if the code is running with user simulation (see https://nicegui.io/documentation/user)."""
    return 'NICEGUI_USER_SIMULATION' in os.environ
