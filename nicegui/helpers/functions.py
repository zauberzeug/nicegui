import asyncio
import functools
import sys
from collections.abc import Awaitable, Callable
from contextlib import AbstractContextManager
from inspect import Parameter, signature
from typing import Any, TypeGuard, TypeVar

from ..awaitable_response import AwaitableResponse

if sys.version_info < (3, 13):
    from asyncio import iscoroutinefunction
else:
    from inspect import iscoroutinefunction

_T = TypeVar('_T')


def is_coroutine_function(obj: Any) -> bool:
    """Check if the object is a coroutine function.

    This function is needed because functools.partial is not a coroutine function, but its func attribute is.
    Note: It will return false for coroutine objects.
    """
    while isinstance(obj, functools.partial):
        obj = obj.func
    return iscoroutinefunction(obj)


def expects_arguments(func: Callable) -> bool:
    """Check if the function expects non-variable arguments without a default value."""
    return any(p.default is Parameter.empty and
               p.kind is not Parameter.VAR_POSITIONAL and
               p.kind is not Parameter.VAR_KEYWORD
               for p in signature(func).parameters.values())


class NoImplicitAwait:
    """Marker base for awaitables that must not be implicitly awaited by event handlers."""


def should_await(result: Any) -> TypeGuard[Awaitable[Any]]:
    """Determine if a result should be awaited.

    Returns ``True`` for awaitables that are not already managed
    (i.e. not an ``AwaitableResponse`` or an ``asyncio.Task``).

    Note: We want to await an awaitable result even if the handler is not an async function (like a lambda statement).

    Subclasses of ``NoImplicitAwait`` are also excluded
    so that chainable mutators returning ``self`` on awaitable elements (like ``Dialog``) are not silently awaited.
    """
    return isinstance(result, Awaitable) and not isinstance(result, (NoImplicitAwait, AwaitableResponse, asyncio.Task))


async def await_with_context(awaitable: Awaitable[_T], context: AbstractContextManager) -> _T:
    """Await an awaitable within a context manager."""
    with context:
        return await awaitable


def normalize_lifecycle_handler(handler: Callable[..., Any], registration: str) -> Callable[..., Any]:
    """Make sure that a lifecycle handler is a synchronous or asynchronous function."""
    if not callable(handler):
        raise TypeError(f'{registration} expects a synchronous or asynchronous function.')
    return handler


def clamp(value: Any, lower: Any, upper: Any) -> Any:
    """Clamp a value to the given bounds, leaving ``None`` untouched.

    A bound of ``None`` is open.
    Bounds given as strings, e.g. unquoted numbers from ``props()``, are converted to floats;
    numeric bounds keep their type, so an integer bound yields an integer value.
    """
    if value is None:
        return None
    if lower is not None:
        value = max(value, float(lower) if isinstance(lower, str) else lower)
    if upper is not None:
        value = min(value, float(upper) if isinstance(upper, str) else upper)
    return value
