from __future__ import annotations

import asyncio
import dataclasses
import time
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, MutableMapping
from contextvars import ContextVar
from typing import TYPE_CHECKING, Any, Literal, TypeVar, cast, dataclass_transform, overload

from . import core
from .logging import log

if TYPE_CHECKING:
    from _typeshed import DataclassInstance

MAX_PROPAGATION_TIME = 0.01

BindingKey = tuple[int, tuple[str, ...]]
Binding = tuple[Any, Any, tuple[str, ...], Callable[[Any], Any] | None]
ActiveLink = tuple[Any, tuple[str, ...], Any, tuple[str, ...], Callable[[Any], Any] | None]

propagation_visited: ContextVar[set[BindingKey] | None] = ContextVar('propagation_visited', default=None)

bindings: defaultdict[BindingKey, list[Binding]] = defaultdict(list)
active_links: list[ActiveLink] = []
_failing_links: dict[int, ActiveLink] = {}  # links that failed in the last refresh step, by their ID
_active_links_added = asyncio.Event()
_binding_keys_by_object: defaultdict[int, set[BindingKey]] = defaultdict(set)

T = TypeVar('T')

_MISSING = object()


def _values_differ(a: Any, b: Any) -> bool:
    # NaN is the only value that differs from itself, so this covers float, Decimal and numpy NaNs alike
    return a is not b and a != b and (a == a or b == b)  # noqa: PLR0124 # pylint: disable=comparison-with-itself


def _get_attribute(obj: object | Mapping, name: tuple[str, ...]) -> Any:
    try:
        for key in name:
            obj = obj[key] if isinstance(obj, Mapping) else getattr(obj, key)
    except (KeyError, AttributeError):
        return _MISSING
    return obj


def _set_attribute(obj: object | Mapping, name: tuple[str, ...], value: Any) -> None:
    for key in name[:-1]:
        if isinstance(obj, MutableMapping):
            obj = obj.setdefault(key, {})
        else:
            type_ = obj.__class__.__name__
            obj = getattr(obj, key, _MISSING)
            if obj is _MISSING:
                raise AttributeError(f'Cannot traverse intermediate attribute "{key}" on object of type {type_}. '
                                     'Only dict intermediates are auto-created for missing keys.')
    if isinstance(obj, MutableMapping):
        obj[name[-1]] = value
    else:
        setattr(obj, name[-1], value)


async def refresh_loop() -> None:
    """Refresh all bindings in an endless loop."""
    global _active_links_added  # pylint: disable=global-statement # noqa: PLW0603
    _active_links_added = asyncio.Event()
    await _active_links_added.wait()
    if core.app.config.binding_refresh_interval is None:
        core.app.config.binding_refresh_interval = 0.1
        log.warning('Starting active binding loop even though it was disabled via binding_refresh_interval=None.')
    while True:
        _refresh_step()
        try:
            await asyncio.sleep(core.app.config.binding_refresh_interval)
        except asyncio.CancelledError:
            break


def _refresh_step() -> None:
    global _failing_links  # pylint: disable=global-statement # noqa: PLW0603
    t = time.monotonic()
    failing_links: dict[int, ActiveLink] = {}
    for link in active_links:
        source_obj, source_name, target_obj, target_name, transform = link
        try:
            if (source_value := _get_attribute(source_obj, source_name)) is not _MISSING:
                value = transform(source_value) if transform else source_value
                target_value = _get_attribute(target_obj, target_name)
                if target_value is _MISSING or _values_differ(target_value, value):
                    _set_attribute(target_obj, target_name, value)
                    _propagate(target_obj, target_name)
        except Exception as e:  # one failing link must not stop the others, which might belong to other clients
            failing_links[id(link)] = link
            if id(link) not in _failing_links:  # report once until the link recovers instead of on every refresh
                core.app.handle_exception(e)
    _failing_links = failing_links
    elapsed = time.monotonic() - t
    if elapsed > MAX_PROPAGATION_TIME:
        log.warning(f'binding propagation for {len(active_links)} active links took {elapsed:.3f} s')


def _propagate(source_obj: Any, source_name: tuple[str, ...], *, only: Binding | None = None) -> None:
    if (id(source_obj), source_name) not in bindings:
        return  # most properties are not bound, so skip setting up the propagation
    token = propagation_visited.set(set())
    try:
        _propagate_recursively(source_obj, source_name, only=only)
    finally:
        propagation_visited.reset(token)


def _propagate_recursively(source_obj: Any, source_name: tuple[str, ...], *,
                           only: Binding | None = None) -> None:
    visited = propagation_visited.get()
    assert visited is not None, 'propagation_visited is not set'

    binding_key = (id(source_obj), source_name)
    visited.add(binding_key)

    if (source_value := _get_attribute(source_obj, source_name)) is _MISSING:
        return

    # iterate over a copy, because a change handler might remove bindings, e.g. by deleting elements;
    # `only` restricts this first step to a single binding, the recursion below follows all bindings again
    targets = [only] if only is not None else list(bindings.get(binding_key, []))
    for _, target_obj, target_name, transform in targets:
        if (id(target_obj), target_name) in visited:
            continue
        if binding_key not in _binding_keys_by_object.get(id(target_obj), ()):
            continue  # the binding has been removed in the meantime

        target_value = transform(source_value) if transform else source_value
        if (current := _get_attribute(target_obj, target_name)) is _MISSING or _values_differ(current, target_value):
            _set_attribute(target_obj, target_name, target_value)
            _propagate_recursively(target_obj, target_name)
            # a change handler might have changed the source value
            if (source_value := _get_attribute(source_obj, source_name)) is _MISSING:
                return


def _check_attribute_exists(obj: Any, name: tuple[str, ...], *, role: Literal['self', 'other']) -> None:
    if _get_attribute(obj, name) is not _MISSING:
        return
    for key in name:
        try:
            obj = obj[key] if isinstance(obj, Mapping) else getattr(obj, key)
        except (KeyError, AttributeError):
            break
    if isinstance(obj, Mapping):
        raise KeyError(
            f'Could not bind non-existing key "{".".join(name)}". '
            f'To allow missing keys (lazy binding), remove {role}_strict=True or add the key before binding.'
        )
    else:
        raise AttributeError(
            f'Could not bind non-existing attribute "{".".join(name)}" on object of type {obj.__class__.__name__}. '
            f'To allow missing attributes (lazy binding), add {role}_strict=False or add the attribute before binding.'
        )


def _check_self_and_other_attribute(self_obj: Any, self_name: tuple[str, ...], other_obj: Any,
                                    other_name: tuple[str, ...],
                                    self_strict: bool | None, other_strict: bool | None) -> None:
    if self_strict or (self_strict is None and not _path_contains_dict(self_obj, self_name)):
        _check_attribute_exists(self_obj, self_name, role='self')
    if other_strict or (other_strict is None and not _path_contains_dict(other_obj, other_name)):
        _check_attribute_exists(other_obj, other_name, role='other')


def _bind_one_way(source_obj: Any, source_name: tuple[str, ...], target_obj: Any, target_name: tuple[str, ...],
                  transform: Callable[[Any], Any] | None) -> None:
    """Register a one-way binding and run its initial propagation."""
    binding_key = (id(source_obj), source_name)
    binding: Binding = (source_obj, target_obj, target_name, transform)
    bindings[binding_key].append(binding)
    _binding_keys_by_object[id(source_obj)].add(binding_key)
    _binding_keys_by_object[id(target_obj)].add(binding_key)
    if not _is_bindable_property(source_obj, source_name):
        active_links.append((source_obj, source_name, target_obj, target_name, transform))
        _active_links_added.set()
    _propagate(source_obj, source_name, only=binding)  # leave other targets alone, they might have changed since


def bind_to(self_obj: Any, self_name: str | tuple[str, ...], other_obj: Any, other_name: str | tuple[str, ...],
            forward: Callable[[Any], Any] | None = None, *,
            self_strict: bool | None = None, other_strict: bool | None = None) -> None:
    """Bind the property of one object to the property of another object.

    The binding works one way only, from the first object to the second.
    The update happens immediately and whenever a value changes.
    The name parameters also accept a tuple of strings for nested keys (*since version 3.10.0*).

    :param self_obj: The object to bind from.
    :param self_name: The name of the property to bind from.
    :param other_obj: The object to bind to.
    :param other_name: The name of the property to bind to.
    :param forward: A function to apply to the value before applying it (default: identity).
    :param self_strict: Whether to check (and raise) if the first object has the specified property
        (default: None, performs a check if the object is not a dictionary, *added in version 3.0.0*).
    :param other_strict: Whether to check (and raise) if the second object has the specified property
        (default: None, performs a check if the object is not a dictionary, *added in version 3.0.0*).
    """
    self_name_tuple = _normalize_name(self_name)
    other_name_tuple = _normalize_name(other_name)
    _check_self_and_other_attribute(self_obj, self_name_tuple, other_obj, other_name_tuple, self_strict, other_strict)
    _bind_one_way(self_obj, self_name_tuple, other_obj, other_name_tuple, forward)


def bind_from(self_obj: Any, self_name: str | tuple[str, ...], other_obj: Any, other_name: str | tuple[str, ...],
              backward: Callable[[Any], Any] | None = None, *,
              self_strict: bool | None = None, other_strict: bool | None = None) -> None:
    """Bind the property of one object from the property of another object.

    The binding works one way only, from the second object to the first.
    The update happens immediately and whenever a value changes.
    The name parameters also accept a tuple of strings for nested keys (*since version 3.10.0*).

    :param self_obj: The object to bind to.
    :param self_name: The name of the property to bind to.
    :param other_obj: The object to bind from.
    :param other_name: The name of the property to bind from.
    :param backward: A function to apply to the value before applying it (default: identity).
    :param self_strict: Whether to check (and raise) if the first object has the specified property (default: None,
        performs a check if the object is not a dictionary, *added in version 3.0.0*).
    :param other_strict: Whether to check (and raise) if the second object has the specified property (default: None,
        performs a check if the object is not a dictionary, *added in version 3.0.0*).
    """
    self_name_tuple = _normalize_name(self_name)
    other_name_tuple = _normalize_name(other_name)
    _check_self_and_other_attribute(self_obj, self_name_tuple, other_obj, other_name_tuple, self_strict, other_strict)
    _bind_one_way(other_obj, other_name_tuple, self_obj, self_name_tuple, backward)


def bind(self_obj: Any, self_name: str | tuple[str, ...], other_obj: Any, other_name: str | tuple[str, ...], *,
         forward: Callable[[Any], Any] | None = None,
         backward: Callable[[Any], Any] | None = None,
         self_strict: bool | None = None,
         other_strict: bool | None = None) -> None:
    """Bind the property of one object to the property of another object.

    The binding works both ways, from the first object to the second and from the second to the first.
    The update happens immediately and whenever a value changes.
    The backward binding takes precedence for the initial synchronization.
    The name parameters also accept a tuple of strings for nested keys (*since version 3.10.0*).

    :param self_obj: First object to bind.
    :param self_name: The name of the first property to bind.
    :param other_obj: The second object to bind.
    :param other_name: The name of the second property to bind.
    :param forward: A function to apply to the value before applying it to the second object (default: identity).
    :param backward: A function to apply to the value before applying it to the first object (default: identity).
    :param self_strict: Whether to check (and raise) if the first object has the specified property (default: None,
        performs a check if the object is not a dictionary, *added in version 3.0.0*).
    :param other_strict: Whether to check (and raise) if the second object has the specified property (default: None,
        performs a check if the object is not a dictionary, *added in version 3.0.0*).
    """
    self_name_tuple = _normalize_name(self_name)
    other_name_tuple = _normalize_name(other_name)
    _check_self_and_other_attribute(self_obj, self_name_tuple, other_obj, other_name_tuple, self_strict, other_strict)
    _bind_one_way(other_obj, other_name_tuple, self_obj, self_name_tuple, backward)
    _bind_one_way(self_obj, self_name_tuple, other_obj, other_name_tuple, forward)


def _normalize_name(name: str | tuple[str, ...]) -> tuple[str, ...]:
    """Convert property name to normalized tuple format."""
    assert name, 'Property name cannot be empty'
    if not isinstance(name, tuple):
        return (name,)
    assert all(isinstance(key, str) for key in name), 'Property name tuple must contain only strings'
    return name


def _path_contains_dict(obj: Any, name: tuple[str, ...]) -> bool:
    """Check if the nested path traverses through any dict/Mapping."""
    for key in name:
        if isinstance(obj, Mapping):
            return True
        if not hasattr(obj, key):
            return False
        obj = getattr(obj, key)
    return False


class BindableProperty:

    def __init__(self, on_change: Callable[..., Any] | None = None) -> None:
        self._change_handler = on_change

    def __set_name__(self, _, name: str) -> None:
        self.name = name  # pylint: disable=attribute-defined-outside-init
        self._attribute_name = '___' + name  # pylint: disable=attribute-defined-outside-init

    def __get__(self, owner: Any, _=None) -> Any:
        return getattr(owner, self._attribute_name)

    def __set__(self, owner: Any, value: Any) -> None:
        attribute_name = self._attribute_name
        has_attr = hasattr(owner, attribute_name)
        previous_value = getattr(owner, attribute_name) if has_attr else None
        value_changed = has_attr and _values_differ(previous_value, value)
        if has_attr and not value_changed:
            return
        setattr(owner, attribute_name, value)
        _propagate(owner, (self.name,))
        if value_changed:
            self._handle_change(owner, value, previous_value)

    def _handle_change(self, owner: Any, value: Any, previous_value: Any) -> None:  # pylint: disable=unused-argument
        """Notify about a changed value.

        The default calls the ``on_change`` handler with the new value only;
        subclasses can override this method to also receive the previous value.
        """
        if self._change_handler is not None:
            self._change_handler(owner, value)


def _is_bindable_property(obj: Any, name: tuple[str, ...]) -> bool:
    """Check whether the attribute is a ``BindableProperty`` that has a value."""
    if len(name) != 1:
        return False
    attribute = next((vars(cls)[name[0]] for cls in type(obj).__mro__ if name[0] in vars(cls)), None)
    return isinstance(attribute, BindableProperty) and hasattr(obj, attribute._attribute_name)  # pylint: disable=protected-access


def _discard_binding_key_from_object_index(obj_id: int, binding_key: BindingKey) -> None:
    keys = _binding_keys_by_object[obj_id]
    keys.discard(binding_key)
    if not keys:
        del _binding_keys_by_object[obj_id]


def remove(objects: Iterable[Any]) -> None:
    """Remove all bindings that involve the given objects.

    :param objects: The objects to remove.
    """
    object_ids = set(map(id, objects))
    affected_binding_keys = {key for obj_id in object_ids for key in _binding_keys_by_object.pop(obj_id, ())}
    if not affected_binding_keys:
        return

    active_links[:] = [link for link in active_links if id(link[0]) not in object_ids and id(link[2]) not in object_ids]
    for binding_key in affected_binding_keys:
        binding_list = bindings[binding_key]
        source_obj_id = binding_key[0]
        # Binding keys are source IDs; target-only removals only prune entries from the binding list.
        if source_obj_id in object_ids:
            for target_obj_id in {id(target_obj) for _, target_obj, _, _ in binding_list} - object_ids:
                _discard_binding_key_from_object_index(target_obj_id, binding_key)
            del bindings[binding_key]
            continue
        remaining_bindings = [binding for binding in binding_list if id(binding[1]) not in object_ids]
        if remaining_bindings:
            binding_list[:] = remaining_bindings
        else:
            del bindings[binding_key]
            _discard_binding_key_from_object_index(source_obj_id, binding_key)


def reset() -> None:
    """Clear all bindings.

    This function is intended for testing purposes only.
    """
    bindings.clear()
    active_links.clear()
    _binding_keys_by_object.clear()


@overload
def bindable_dataclass(cls: type[T], /, *,
                       bindable_fields: Iterable[str] | None = ...,
                       **kwargs: Any) -> type[T]: ...


@overload
def bindable_dataclass(cls: None = ..., /, *,
                       bindable_fields: Iterable[str] | None = ...,
                       **kwargs: Any) -> Callable[[type[T]], type[T]]: ...


@dataclass_transform()
def bindable_dataclass(cls: type[T] | None = None, /, *,
                       bindable_fields: Iterable[str] | None = None,
                       **kwargs: Any) -> type[T] | Callable[[type[T]], type[T]]:
    r"""A decorator that transforms a class into a dataclass with bindable fields.

    This decorator extends the functionality of ``dataclasses.dataclass`` by making specified fields bindable.
    If ``bindable_fields`` is provided, only the listed fields are made bindable.
    Otherwise, all fields are made bindable by default.

    *Added in version 2.11.0*

    :param cls: class to be transformed into a dataclass
    :param bindable_fields: optional list of field names to make bindable (defaults to all fields)
    :param \*\*kwargs: optional keyword arguments to be forwarded to ``dataclasses.dataclass``.
        Usage of ``slots=True`` and ``frozen=True`` are not supported and will raise a ValueError.

    :return: resulting dataclass type
    """
    if cls is None:
        def wrap(cls_: type[T]) -> type[T]:
            return bindable_dataclass(cls_, bindable_fields=bindable_fields, **kwargs)
        return wrap

    for unsupported_option in ('slots', 'frozen'):
        if kwargs.get(unsupported_option):
            raise ValueError(f'`{unsupported_option}=True` is not supported with bindable_dataclass')

    dataclass: type[T] = dataclasses.dataclass(**kwargs)(cls)
    fields = {field.name: field for field in dataclasses.fields(cast('type[DataclassInstance]', dataclass))}
    if bindable_fields is None:
        bindable_fields = fields
    for field_name in bindable_fields:
        if field_name not in fields:
            raise ValueError(f'"{field_name}" is not a dataclass field')
        bindable_property = BindableProperty()
        bindable_property.__set_name__(dataclass, field_name)
        setattr(dataclass, field_name, bindable_property)
        field = fields[field_name]
        if not field.init and field.default is not dataclasses.MISSING:
            # "__init__" leaves such a field to the class attribute, which the property has just replaced
            setattr(dataclass, bindable_property._attribute_name, field.default)  # pylint: disable=protected-access
    return dataclass
