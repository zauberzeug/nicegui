from __future__ import annotations

import abc
import time
import weakref
from collections.abc import Callable, Collection, Iterable
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, Self, SupportsIndex, TypeVar, cast, overload

from . import core, events, helpers

if TYPE_CHECKING:
    from _typeshed import SupportsKeysAndGetItem, SupportsRichComparison, SupportsRichComparisonT

_T = TypeVar('_T')
_T2 = TypeVar('_T2')
_KT = TypeVar('_KT')
_VT = TypeVar('_VT')
_KT2 = TypeVar('_KT2')
_VT2 = TypeVar('_VT2')

_MISSING = object()


class ObservableCollection(abc.ABC):  # noqa: B024
    # pylint: disable=assigning-non-slot
    if not TYPE_CHECKING:  # hidden from mypy, which would otherwise reject the attribute assignments in __init__
        __slots__ = ()  # non-empty slots would conflict with dict/list/set; the concrete subclasses declare them

    def __init__(self, *,
                 factory: Callable,
                 data: Collection | None,
                 on_change: Callable | None,
                 _parent: ObservableCollection | None,
                 ) -> None:
        super().__init__(factory() if data is None else data)  # type: ignore[call-arg]
        self._parent = _parent
        self.last_modified = time.time()
        # immutable empty tuples are shared, so collections without handlers or observers cost no extra list each
        self._change_handlers: tuple[tuple[Callable, bool], ...] = \
            ((on_change, helpers.expects_arguments(on_change)),) if on_change else ()
        self._observer_refs: tuple[weakref.ref[ObservableCollection], ...] = ()
        self._has_repeats = False  # whether an observable item might be contained more than once

    @property
    def _parent(self) -> ObservableCollection | None:
        return self._parent_ref() if self._parent_ref is not None else None

    @_parent.setter
    def _parent(self, parent: ObservableCollection | None) -> None:
        # the reference is weak so that items don't keep discarded parent collections alive
        self._parent_ref = weakref.ref(parent) if parent is not None else None

    @property
    def change_handlers(self) -> list[Callable]:
        """Return a list of all change handlers registered on this collection and its parents and observers."""
        return [handler for handler, _ in self._change_handlers_with_args]

    @property
    def _change_handlers_with_args(self) -> list[tuple[Callable, bool]]:
        """Return change handlers with pre-resolved ``expect_args`` flag, including those of parents and observers."""
        return self._collect_change_handlers(set())

    def _collect_change_handlers(self, seen: set[int], *, touch: bool = False) -> list[tuple[Callable, bool]]:
        """Collect handlers for one change propagation, visiting each collection at most once.

        A collection can be reached through several paths when an item is shared between collections
        (or when collections contain each other), but its handlers must only run once per change.
        With ``touch``, ancestors reached through the parent chain also get their ``last_modified``
        refreshed, like observers do in their own ``_handle_change``.
        """
        if id(self) in seen:
            return []
        seen.add(id(self))
        if touch:
            self.last_modified = time.time()
        # the own update takes no arguments, so skip the signature check; created on demand to not store a bound method
        change_handlers = [(own_update, False)] if (own_update := self._own_update) is not None else []
        change_handlers.extend(self._change_handlers)
        observers = [ref() for ref in self._observer_refs]
        change_handlers.extend(
            (lambda observer=observer: observer._handle_change(seen), False)  # pylint: disable=protected-access
            for observer in observers if observer is not None)
        if self._parent is not None:
            parent_handlers = self._parent._collect_change_handlers(seen, touch=touch)  # pylint: disable=protected-access
            change_handlers.extend(parent_handlers)
        return change_handlers

    def _handle_change(self, seen: set[int] | None = None) -> None:
        if seen is None:
            seen = set()
        elif id(self) in seen:
            return
        self.last_modified = time.time()
        # NOTE: fast path for element props, classes and style; the condition mirrors the handler sources
        # of _collect_change_handlers and the except clause the exception handling of events.handle_event
        if not self._change_handlers and not self._observer_refs and self._parent_ref is None:
            seen.add(id(self))
            if (own_update := self._own_update) is not None:
                try:
                    own_update()  # pylint: disable=not-callable
                except Exception as e:
                    core.app.handle_exception(e)
            return
        for handler, expect_args in self._collect_change_handlers(seen, touch=True):
            events.handle_event(handler, events.ObservableChangeEventArguments(sender=self), expect_args=expect_args)

    @property
    def _own_update(self) -> Callable[[], None] | None:
        """Update method of a subclass that is called first on every change, e.g. to update the element of its props."""
        return None

    def on_change(self, handler: Callable) -> None:
        """Register a handler to be called when the collection changes."""
        if handler != self._handle_change:  # pylint: disable=comparison-with-callable
            self._change_handlers = (*self._change_handlers, (handler, helpers.expects_arguments(handler)))

    def _register_observer(self, observer: ObservableCollection) -> bool:
        """Register a collection which contains this collection and should be notified about changes.

        Return ``False`` if it was registered already.
        """
        if observer is self or observer is self._parent:
            return False
        alive_refs = [ref for ref in self._observer_refs if ref() is not None]
        if any(ref() is observer for ref in alive_refs):
            return False
        self._observer_refs = (*alive_refs, weakref.ref(observer))
        return True

    def _unregister_observer(self, observer: ObservableCollection) -> None:
        """Unregister a collection so that it is no longer notified about changes."""
        if self._parent is observer:
            self._parent = None
        self._observer_refs = tuple(ref for ref in self._observer_refs if ref() is not None and ref() is not observer)

    @overload
    def _observe(self, data: dict[_KT, _VT]) -> ObservableDict[_KT, _VT]:
        ...

    @overload
    def _observe(self, data: list[_T]) -> ObservableList[_T]:
        ...

    @overload
    def _observe(self, data: set[_T]) -> ObservableSet[_T]:
        ...

    @overload
    def _observe(self, data: ObservableCollection) -> ObservableCollection:
        ...

    @overload
    def _observe(self, data: _T) -> _T:
        ...

    def _observe(self, data: _T | dict | list | set | ObservableCollection
                 ) -> _T | ObservableDict | ObservableList | ObservableSet | ObservableCollection:
        if isinstance(data, ObservableCollection):
            if not data._register_observer(self):  # pylint: disable=protected-access
                self._has_repeats = True
            return data
        if isinstance(data, dict):
            return ObservableDict(data, _parent=self)
        if isinstance(data, list):
            return ObservableList(data, _parent=self)
        if isinstance(data, set):
            return ObservableSet(data, _parent=self)
        return data

    def _unobserve(self, *items: object) -> None:
        removed = [item for item in items if isinstance(item, ObservableCollection)]
        if not removed:
            return
        if self._has_repeats:  # otherwise removed items can't be contained anymore, so skip the search
            values: Iterable = self.values() if isinstance(self, dict) else cast(Iterable, self)
            ids = [id(value) for value in values if isinstance(value, ObservableCollection)]
            contained_ids = set(ids)
            self._has_repeats = len(contained_ids) < len(ids)
            removed = [item for item in removed if id(item) not in contained_ids]
        for item in removed:
            item._unregister_observer(self)  # pylint: disable=protected-access

    def __reduce__(self) -> tuple[type[ObservableCollection], tuple]:
        # reconstruct from plain contents so that the observer wiring (weak references, which are not picklable)
        # is rebuilt by __init__ instead of being pickled; a freshly loaded tree has no observers yet.
        # copy.copy and copy.deepcopy use this as well, so copies are detached from the original's parent.
        if isinstance(self, dict):
            return ObservableDict, (dict(self),)
        if isinstance(self, list):
            return ObservableList, (list(self),)
        if isinstance(self, set):
            return ObservableSet, (set(self),)
        raise NotImplementedError(f'ObservableCollection.__reduce__ not implemented for {type(self)}')


class ObservableDict(ObservableCollection, dict[_KT, _VT]):
    __slots__ = ('__weakref__', '_change_handlers', '_has_repeats', '_observer_refs', '_parent_ref', 'last_modified')

    def __init__(self,
                 data: dict[_KT, _VT] | None = None,
                 *,
                 on_change: Callable | None = None,
                 _parent: ObservableCollection | None = None,
                 ) -> None:
        super().__init__(factory=dict, data=data, on_change=on_change, _parent=_parent)
        for key, value in self.items():
            super().__setitem__(key, self._observe(value))

    @overload
    def pop(self, k: _KT, /) -> _VT:
        ...

    @overload
    def pop(self, k: _KT, d: _VT, /) -> _VT:
        ...

    @overload
    def pop(self, k: _KT, d: _T, /) -> _VT | _T:
        ...

    def pop(self, k: _KT, d: object = _MISSING, /) -> object:
        try:
            item = super().pop(k)
        except KeyError:  # nothing was removed, so skip _unobserve/_handle_change below
            if d is _MISSING:
                raise
            return d
        self._unobserve(item)
        self._handle_change()
        return item

    def popitem(self) -> tuple[_KT, _VT]:
        item = super().popitem()
        self._unobserve(item[1])
        self._handle_change()
        return item

    @overload
    def update(self, m: SupportsKeysAndGetItem[_KT, _VT], /) -> None:
        ...

    @overload
    def update(self: ObservableDict[str, _VT], m: SupportsKeysAndGetItem[str, _VT], /, **kwargs: _VT) -> None:
        ...

    @overload
    def update(self, m: Iterable[tuple[_KT, _VT]], /) -> None:
        ...

    @overload
    def update(self: ObservableDict[str, _VT], m: Iterable[tuple[str, _VT]], /, **kwargs: _VT) -> None:
        ...

    @overload
    def update(self: ObservableDict[str, _VT], /, **kwargs: _VT) -> None:
        ...

    def update(self, m: SupportsKeysAndGetItem | Iterable[tuple] = (), /, **kwargs: object) -> None:
        new_items = cast('dict[_KT, _VT]', dict(m, **kwargs))
        if not new_items:
            return
        old_values = [self[key] for key in new_items if key in self]
        super().update({key: self._observe(value) for key, value in new_items.items()})
        self._unobserve(*old_values)
        self._handle_change()

    def clear(self) -> None:
        values = list(self.values())
        super().clear()
        self._unobserve(*values)
        self._handle_change()

    @overload
    def setdefault(self: ObservableDict[_KT, _T | None], key: _KT, default: None = None, /) -> _T | None:
        ...

    @overload
    def setdefault(self, key: _KT, default: _VT, /) -> _VT:
        ...

    def setdefault(self, key: _KT, default: _VT | None = None, /) -> object:
        if key in self:
            return super().__getitem__(key)
        item = super().setdefault(key, self._observe(cast(_VT, default)))
        self._handle_change()
        return item

    def __setitem__(self, key: _KT, value: _VT, /) -> None:
        old_value = self.get(key)
        super().__setitem__(key, self._observe(value))
        self._unobserve(old_value)
        self._handle_change()

    def __delitem__(self, key: _KT, /) -> None:
        item = self[key]
        super().__delitem__(key)
        self._unobserve(item)
        self._handle_change()

    def __or__(self, other: dict[_KT2, _VT2]) -> dict[_KT | _KT2, _VT | _VT2]:
        return super().__or__(other)

    def __ior__(self,  # type: ignore[misc,override]  # See https://stackoverflow.com/a/78844946
                other:  SupportsKeysAndGetItem[_KT, _VT] | Iterable[tuple[_KT, _VT]]) -> Self:
        self.update(other)
        return self


class ObservableList(ObservableCollection, list[_T]):
    __slots__ = ('__weakref__', '_change_handlers', '_has_repeats', '_observer_refs', '_parent_ref', 'last_modified')

    def __init__(self,
                 data: list[_T] | None = None,
                 *,
                 on_change: Callable | None = None,
                 _parent: ObservableCollection | None = None,
                 ) -> None:
        super().__init__(factory=list, data=data, on_change=on_change, _parent=_parent)
        for i, item in enumerate(self):
            super().__setitem__(i, self._observe(item))

    def append(self, item: _T) -> None:
        super().append(self._observe(item))
        self._handle_change()

    def extend(self, iterable: Iterable[_T]) -> None:
        # materialize first, so a failing iterable does not leave observed items behind which were never added
        items = [self._observe(item) for item in list(iterable)]
        if not items:
            return
        super().extend(items)
        self._handle_change()

    def insert(self, index: SupportsIndex, obj: _T) -> None:
        item = self._observe(obj)
        try:
            super().insert(index, item)
        except Exception:
            self._unobserve(item)  # e.g. an invalid index type
            raise
        self._handle_change()

    def remove(self, value: _T) -> None:
        self.pop(super().index(value))

    def pop(self, index: SupportsIndex = -1) -> _T:
        item = super().pop(index)
        self._unobserve(item)
        self._handle_change()
        return item

    def clear(self) -> None:
        items = list(self)
        super().clear()
        self._unobserve(*items)
        self._handle_change()

    @overload
    def sort(self: ObservableList[SupportsRichComparisonT], *, key: None = None, reverse: bool = False) -> None:
        ...

    @overload
    def sort(self, *, key: Callable[[_T], SupportsRichComparison], reverse: bool = False) -> None:
        ...

    def sort(self, *, key: Callable[[_T], SupportsRichComparison] | None = None, reverse: bool = False) -> None:
        super().sort(key=key, reverse=reverse)
        self._handle_change()

    def reverse(self) -> None:
        super().reverse()
        self._handle_change()

    def __delitem__(self, key: SupportsIndex | slice[SupportsIndex | None]) -> None:
        items = self[key] if isinstance(key, slice) else [self[key]]
        super().__delitem__(key)
        self._unobserve(*items)
        self._handle_change()

    @overload
    def __setitem__(self, key: SupportsIndex, value: _T, /) -> None:
        ...

    @overload
    def __setitem__(self, key: slice[SupportsIndex | None], value: Iterable[_T], /) -> None:
        ...

    def __setitem__(self, key: SupportsIndex | slice[SupportsIndex | None], value: _T | Iterable[_T], /) -> None:
        if isinstance(key, slice):
            old_items = self[key]
            # materialize first, so a failing iterable does not leave observed items behind which were never added
            new_items = [self._observe(item) for item in list(cast('Iterable[_T]', value))]
            try:
                super().__setitem__(key, new_items)
            except Exception:
                self._unobserve(*new_items)  # e.g. an extended slice with a mismatched number of items
                raise
            self._unobserve(*old_items)
        else:
            old_item = self[key]
            super().__setitem__(key, self._observe(cast(_T, value)))
            self._unobserve(old_item)
        self._handle_change()

    def __add__(self, other: list[_T2]) -> list[_T | _T2]:
        return super().__add__(other)

    def __iadd__(self, other: Iterable[_T]) -> Self:  # type: ignore[misc,override]
        self.extend(other)
        return self

    def __mul__(self, other: SupportsIndex) -> list[_T]:
        return super().__mul__(other)

    def __imul__(self, other: SupportsIndex) -> Self:
        old_items = list(self)
        super().__imul__(other)
        if len(self) == len(old_items):
            return self
        self._has_repeats = True
        self._unobserve(*old_items)
        self._handle_change()
        return self


class ObservableSet(ObservableCollection, set[_T]):
    __slots__ = ('_change_handlers', '_has_repeats', '_observer_refs', '_parent_ref', 'last_modified')

    def __init__(self,
                 data: set[_T] | None = None,
                 *,
                 on_change: Callable | None = None,
                 _parent: ObservableCollection | None = None,
                 ) -> None:
        super().__init__(factory=set, data=data, on_change=on_change, _parent=_parent)
        for item in self:
            super().add(self._observe(item))

    def add(self, item: _T) -> None:
        if item in self:
            return
        super().add(self._observe(item))
        self._handle_change()

    def remove(self, item: _T) -> None:
        super().remove(item)
        self._unobserve(item)
        self._handle_change()

    def discard(self, item: object) -> None:
        if item in self:
            self.remove(cast(_T, item))

    def pop(self) -> _T:
        item = super().pop()
        self._unobserve(item)
        self._handle_change()
        return item

    def clear(self) -> None:
        items = list(self)
        super().clear()
        self._unobserve(*items)
        self._handle_change()

    def update(self, *s: Iterable[_T]) -> None:
        items = set().union(*s)
        if items <= self:
            return
        super().update({self._observe(item) for item in items})
        self._handle_change()

    def intersection_update(self, *s: Iterable[object]) -> None:
        old_items = list(self)
        super().intersection_update(*s)
        if len(self) == len(old_items):
            return
        self._unobserve(*old_items)
        self._handle_change()

    def difference_update(self, *s: Iterable[object]) -> None:
        old_items = list(self)
        super().difference_update(*s)
        if len(self) == len(old_items):
            return
        self._unobserve(*old_items)
        self._handle_change()

    def symmetric_difference_update(self, *s: Iterable[_T]) -> None:
        items = set().union(*s)
        if not items:
            return
        old_items = list(self)
        super().symmetric_difference_update({self._observe(item) for item in items})
        self._unobserve(*old_items)
        self._handle_change()

    def __or__(self, other: AbstractSet[_T2]) -> set[_T | _T2]:
        return super().__or__(other)

    def __ior__(self, other: AbstractSet[_T]) -> Self:  # type: ignore[misc,override]
        self.update(other)
        return self

    def __and__(self, other: AbstractSet[object]) -> set[_T]:
        return super().__and__(other)

    def __iand__(self, other: AbstractSet[object]) -> Self:
        self.intersection_update(other)
        return self

    def __sub__(self, other: AbstractSet[object]) -> set[_T]:
        return super().__sub__(other)

    def __isub__(self, other: AbstractSet[object]) -> Self:
        self.difference_update(other)
        return self

    def __xor__(self, other: AbstractSet[_T2]) -> set[_T | _T2]:
        return super().__xor__(other)

    def __ixor__(self, other: AbstractSet[_T]) -> Self:  # type: ignore[misc,override]
        self.symmetric_difference_update(other)
        return self
