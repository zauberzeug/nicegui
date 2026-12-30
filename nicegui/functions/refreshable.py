from __future__ import annotations

import asyncio
import copy
import functools
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Concatenate, Generic, ParamSpec, Self, TypeVar, cast

from .. import background_tasks, helpers
from ..awaitable_response import AwaitableResponse
from ..element import Element

_S = TypeVar('_S')
_T = TypeVar('_T')
_P = ParamSpec('_P')

_current_target: ContextVar[RefreshableTarget | None] = ContextVar('current_target', default=None)


@dataclass(kw_only=True, slots=True)
class RefreshableTarget:
    container: RefreshableContainer
    refreshable: refreshable
    instance: Any
    args: tuple[Any, ...]
    kwargs: dict[str, Any]

    locals: list[Any] = field(default_factory=list)
    next_index: int = 0

    def run(self, func: Callable[..., _T]) -> _T:
        """Run the function and return the result."""
        self.next_index = 0

        with self._activate():
            if self.instance is None:
                result = func(*self.args, **self.kwargs)
            else:
                result = func(self.instance, *self.args, **self.kwargs)

        if helpers.should_await(result):
            task = background_tasks.create(result, name='refreshable', handle_exceptions=False,
                                           context=self._activate())
            self.container.task = task
            return cast(_T, self._wait_for_latest_run(task))

        return result

    async def _wait_for_latest_run(self, own_task: asyncio.Task) -> Any:
        """Wait until there is no newer run, because each refresh cancels the previous one."""
        while True:
            task = self.container.task
            assert task is not None
            try:
                await asyncio.wait([task])
            except asyncio.CancelledError:
                # the caller gave up, e.g. after a timeout, so stop its own run (a newer one belongs to another caller)
                if not own_task.cancelling():
                    own_task.cancel()
                await own_task  # let it clean up first, and raise its error, if any
                raise
            if task is self.container.task:
                return None if task.cancelled() else task.result()

    @contextmanager
    def _activate(self) -> Iterator[None]:
        """Enter the container and let ``ui.state`` belong to this target until leaving it again."""
        previous_target = _current_target.get()
        _current_target.set(self)
        try:
            with self.container:
                yield
        finally:
            _current_target.set(previous_target)


class RefreshableContainer(Element, component='refreshable.js'):
    task: asyncio.Task | None = None  # the latest run of an async function

    def cancel(self) -> None:
        """Cancel the current run, if any."""
        if self.task is not None:
            self.task.cancel()

    def _handle_delete(self) -> None:
        self.cancel()
        super()._handle_delete()


class refreshable(Generic[_P, _T]):
    __wrapped__: Callable[..., Any]  # provides the signature, e.g. for using the refreshable as a page builder

    def __init__(self, func: Callable[_P, _T]) -> None:
        """Refreshable UI functions

        The ``@ui.refreshable`` decorator allows you to create functions that have a ``refresh`` method.
        This method will automatically delete all elements created by the function and recreate them.

        For decorating refreshable methods in classes, there is a ``@ui.refreshable_method`` decorator,
        which is equivalent but prevents static type checking errors.
        """
        functools.update_wrapper(self, func, updated=())  # without its attributes, which might hide ours like `refresh`
        self.func = func
        self.instance = None
        self.targets: list[RefreshableTarget] = []

    def __get__(self, instance, _) -> Self:
        if instance is None:
            return self
        bound = copy.copy(self)  # like a bound method, it keeps its instance, but it shares the list of targets
        bound.instance = instance
        bound.__wrapped__ = functools.partial(self.func, instance)
        return bound

    def __eq__(self, other: object) -> bool:
        # like bound methods, copies for the same function and the same instance are equal, e.g. for `Event.unsubscribe`
        if not isinstance(other, refreshable):
            return NotImplemented
        return self.targets is other.targets and self.instance is other.instance

    def __hash__(self) -> int:
        return hash((id(self.targets), id(self.instance)))  # the instance itself might not be hashable

    def __call__(self, *args: _P.args, **kwargs: _P.kwargs) -> _T:
        self.prune()
        target = RefreshableTarget(container=RefreshableContainer(), refreshable=self, instance=self.instance,
                                   args=args, kwargs=kwargs)
        self.targets.append(target)
        return target.run(self.func)

    def refresh(self, *args: Any, **kwargs: Any) -> AwaitableResponse:
        """Refresh the UI elements created by this function.

        This method accepts the same arguments as the function itself or a subset of them.
        It will combine the arguments passed to the function with the arguments passed to this method.

        If the function is awaited, it will wait for all async refresh operations to complete.
        Otherwise, the refresh operations are executed in the background as fire-and-forget tasks.

        If an async function is still running, it is cancelled and started again with the latest arguments and state.
        Refreshes that keep arriving faster than the function completes therefore never show its content.
        Slow work like loading data should happen before calling refresh, so that the function itself only builds the UI.
        """
        self.prune()
        instance = self.instance

        async def execute() -> None:
            if awaitables := self._execute_refresh(args, kwargs, instance=instance):
                await asyncio.gather(*awaitables)

        name = getattr(self.func, '__name__', self.func)
        return AwaitableResponse(execute, execute, name=f'refresh {name}')

    def _execute_refresh(self, args: tuple[Any, ...], kwargs: dict[str, Any], *, instance: Any) -> list[Awaitable[Any]]:
        """Execute the refresh and return a list of awaitables for async functions."""
        awaitables: list[Awaitable[Any]] = []
        for target in list(self.targets):  # running a function might add, delete or prune targets
            if target.instance is not instance or target.container.is_deleted:
                continue
            target.container.cancel()
            target.container.clear()
            target.args = args or target.args
            target.kwargs.update(kwargs)
            try:
                result = target.run(self.func)
            except TypeError as e:
                if 'got multiple values for argument' in str(e):
                    function = str(e).split()[0].split('.')[-1]
                    parameter = str(e).split()[-1]
                    raise TypeError(f'{parameter} needs to be consistently passed to {function} '
                                    'either as positional or as keyword argument') from e
                raise
            if helpers.should_await(result):
                awaitables.append(result)

        return awaitables

    def prune(self) -> None:
        """Remove all targets that are no longer on a page with a client connection.

        This method is called automatically before each refresh.
        """
        self.targets[:] = [target for target in self.targets if not target.container.is_deleted]


class refreshable_method(Generic[_S, _P, _T], refreshable[_P, _T]):

    def __init__(self, func: Callable[Concatenate[_S, _P], _T]) -> None:
        """Refreshable UI methods

        The ``@ui.refreshable_method`` decorator allows you to create methods that have a ``refresh`` method.
        This method will automatically delete all elements created by the function and recreate them.
        """
        super().__init__(func)  # type: ignore[arg-type]


def state(value: Any) -> tuple[Any, Callable[[Any], None]]:
    """Create a state variable that automatically updates its refreshable UI container.

    :param value: The initial value of the state variable.

    :return: A tuple containing the current value and a function to update the value.
    """
    target = cast(RefreshableTarget, _current_target.get())

    try:
        index = target.next_index
    except AttributeError as e:
        raise RuntimeError('ui.state() can only be used inside a @ui.refreshable function') from e

    if index >= len(target.locals):
        target.locals.append(value)
    else:
        value = target.locals[index]

    def set_value(new_value: Any) -> None:
        if target.locals[index] == new_value:
            return
        target.locals[index] = new_value
        target.refreshable.refresh()

    target.next_index += 1

    return value, set_value
