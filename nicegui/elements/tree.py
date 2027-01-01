import asyncio
import inspect
from collections.abc import Awaitable, Callable, Iterator
from typing import Literal, Self

from ..defaults import DEFAULT_PROP, resolve_defaults
from ..events import (
    GenericEventArguments,
    Handler,
    TreeLazyLoadEventArguments,
    ValueChangeEventArguments,
    handle_event,
)
from .mixins.filter_element import FilterElement

LazyLoadHandler = Callable[[TreeLazyLoadEventArguments], list[dict] | Awaitable[list[dict]]]


class Tree(FilterElement):

    @resolve_defaults
    def __init__(self,
                 nodes: list[dict], *,
                 node_key: str = DEFAULT_PROP | 'id',
                 label_key: str = DEFAULT_PROP | 'label',
                 children_key: str = DEFAULT_PROP | 'children',
                 on_select: Handler[ValueChangeEventArguments[str | None]] | None = None,
                 on_expand: Handler[ValueChangeEventArguments[list[str]]] | None = None,
                 on_tick: Handler[ValueChangeEventArguments[list[str]]] | None = None,
                 tick_strategy: Literal['leaf', 'leaf-filtered', 'strict'] | None = DEFAULT_PROP | None,
                 on_lazy_load: LazyLoadHandler | None = None,
                 ) -> None:
        """Tree

        Display hierarchical data using Quasar's `QTree <https://quasar.dev/vue-components/tree>`_ component.
        Updates can be pushed to the tree by updating ``.props['nodes']``.

        If using IDs, make sure they are unique within the whole tree.

        To use checkboxes and ``on_tick``, set the ``tick_strategy`` parameter to "leaf", "leaf-filtered" or "strict".

        To load children on demand, mark nodes with ``'lazy': True`` and pass an ``on_lazy_load`` callback.
        It receives the expanded node and returns its children, which are then stored in the node.

        :param nodes: hierarchical list of node objects
        :param node_key: property name of each node object that holds its unique id (default: "id")
        :param label_key: property name of each node object that holds its label (default: "label")
        :param children_key: property name of each node object that holds its list of children (default: "children")
        :param on_select: callback which is invoked when the node selection changes
        :param on_expand: callback which is invoked when the node expansion changes
        :param on_tick: callback which is invoked when a node is ticked or unticked
        :param tick_strategy: whether and how to use checkboxes ("leaf", "leaf-filtered" or "strict"; default: ``None``)
        :param on_lazy_load: callback returning the children of a lazy node when it is expanded for the first time (*added in version 4.3.0*)
        """
        super().__init__(tag='q-tree', filter=None)
        self._props['nodes'] = nodes
        self._props['node-key'] = node_key
        self._props['label-key'] = label_key
        self._props['children-key'] = children_key
        if on_select:
            self._props['selected'] = None
        if on_expand:
            self._props['expanded'] = []
        if on_tick or tick_strategy:
            self._props['ticked'] = []
            self._props['tick-strategy'] = tick_strategy or 'leaf'
        self._select_handlers = [on_select] if on_select else []
        self._expand_handlers = [on_expand] if on_expand else []
        self._tick_handlers = [on_tick] if on_tick else []
        self._lazy_load_handler: LazyLoadHandler | None = None
        if on_lazy_load:
            self.on_lazy_load(on_lazy_load)

        # https://github.com/zauberzeug/nicegui/issues/1385
        self._props.add_warning('default-expand-all',
                                'The prop "default-expand-all" is not supported by `ui.tree`. '
                                'Use ".expand()" instead.')

        def register_change_handlers(name: str, handlers: list[Handler]) -> None:
            def handle(e: GenericEventArguments) -> None:
                previous_value = self._props.get(name)
                if self._props.get(name) != e.args:
                    self._props[name] = e.args
                args = ValueChangeEventArguments(sender=self, client=self.client,
                                                 value=e.args, previous_value=previous_value)
                for handler in handlers:
                    handle_event(handler, args)
            # apply the new prop immediately on the client so quick consecutive actions do not overwrite each other
            self.on(f'update:{name}', handle,
                    js_handler=f'(value) => {{ mounted_app.elements[{self.id}].props["{name}"] = value; emit(value); }}')
        register_change_handlers('selected', self._select_handlers)
        register_change_handlers('expanded', self._expand_handlers)
        register_change_handlers('ticked', self._tick_handlers)

    def on_select(self, callback: Handler[ValueChangeEventArguments[str | None]]) -> Self:
        """Add a callback to be invoked when the selection changes."""
        self._props.setdefault('selected', None)
        self._select_handlers.append(callback)
        return self

    def on_lazy_load(self, callback: LazyLoadHandler) -> Self:
        """Set the callback returning the children of a lazy node when it is expanded for the first time.

        *Added in version 4.3.0*
        """
        if self._lazy_load_handler is None:
            # let the node hold the loading state instead of QTree, which would keep it when nodes are replaced
            self.on('lazy-load', self._handle_lazy_load, js_handler='(e) => { e.fail(); emit({key: e.key}); }')
        self._lazy_load_handler = callback
        return self

    async def _handle_lazy_load(self, e: GenericEventArguments) -> None:
        key = e.args['key']
        node = next((n for n in self.nodes() if n.get(self._props['node-key']) == key), None)
        if node is None or node.get('lazy') is not True or self._lazy_load_handler is None:
            return
        node['lazy'] = 'loading'
        try:
            result = self._lazy_load_handler(TreeLazyLoadEventArguments(sender=self, client=self.client,
                                                                        node=node, key=key))
            children = await result if inspect.isawaitable(result) else result
        except (Exception, asyncio.CancelledError):
            node['lazy'] = True
            self.update()
            raise
        if all(n is not node for n in self.nodes()):
            return
        node[self._props['children-key']] = children
        del node['lazy']
        self.update()
        self.run_method('setExpanded', key, True)

    def select(self, node_key: str | None) -> Self:
        """Select the given node.

        :param node_key: node key to select
        """
        self._props.setdefault('selected', None)
        if self._props['selected'] != node_key:
            self._props['selected'] = node_key
        return self

    def deselect(self) -> Self:
        """Remove node selection."""
        return self.select(None)

    def on_expand(self, callback: Handler[ValueChangeEventArguments[list[str]]]) -> Self:
        """Add a callback to be invoked when the expansion changes."""
        self._props.setdefault('expanded', [])
        self._expand_handlers.append(callback)
        return self

    def on_tick(self, callback: Handler[ValueChangeEventArguments[list[str]]]) -> Self:
        """Add a callback to be invoked when a node is ticked or unticked."""
        self._props.setdefault('ticked', [])
        self._props.setdefault('tick-strategy', 'leaf')
        self._tick_handlers.append(callback)
        return self

    def tick(self, node_keys: list[str] | None = None) -> Self:
        """Tick the given nodes.

        :param node_keys: list of node keys to tick or ``None`` to tick all nodes (default: ``None``)
        """
        self._props.setdefault('ticked', [])
        self._props['ticked'][:] = self._find_node_keys(node_keys).union(self._props['ticked'])
        return self

    def untick(self, node_keys: list[str] | None = None) -> Self:
        """Remove tick from the given nodes.

        :param node_keys: list of node keys to untick or ``None`` to untick all nodes (default: ``None``)
        """
        self._props.setdefault('ticked', [])
        self._props['ticked'][:] = set(self._props['ticked']).difference(self._find_node_keys(node_keys))
        return self

    def expand(self, node_keys: list[str] | None = None) -> Self:
        """Expand the given nodes.

        :param node_keys: list of node keys to expand (default: all nodes)
        """
        self._props.setdefault('expanded', [])
        self._props['expanded'][:] = self._find_node_keys(node_keys).union(self._props['expanded'])
        return self

    def collapse(self, node_keys: list[str] | None = None) -> Self:
        """Collapse the given nodes.

        :param node_keys: list of node keys to collapse (default: all nodes)
        """
        self._props.setdefault('expanded', [])
        self._props['expanded'][:] = set(self._props['expanded']).difference(self._find_node_keys(node_keys))
        return self

    def nodes(self, *, visible: bool | None = None) -> Iterator[dict]:
        """Iterate over all nodes.

        Visibility is derived from the ``expanded`` prop and the ``filter``:
        A node is visible if all its ancestors are expanded and its label (or that of a descendant) matches the filter.
        Without an ``expanded`` prop, i.e. without ``on_expand``, ``expand()`` or ``collapse()``,
        all nodes are considered collapsed, as initially in the browser;
        expansion changes made in the browser are not tracked in this case.

        *Updated in version 4.2.0: Visibility respects the filter, and a tree without an expanded prop counts as collapsed.*

        :param visible: if ``True``, only visible nodes are returned; if ``False``, only invisible nodes are returned; if ``None``, all nodes are returned (default: ``None``)
        """
        expanded = self._props.get('expanded') or []
        filter_ = (self._props.get('filter') or '').lower()
        NODE_KEY = self._props['node-key']
        LABEL_KEY = self._props['label-key']
        CHILDREN_KEY = self._props['children-key']

        def matches_filter(node: dict) -> bool:
            if not filter_:
                return True
            label = node.get(LABEL_KEY)
            if label is not None and filter_ in str(label).lower():
                return True
            return any(matches_filter(child) for child in node.get(CHILDREN_KEY) or [])

        def iterate_nodes(nodes: list[dict], parent_is_visible: bool = True) -> Iterator[dict]:
            for node in nodes:
                is_visible = parent_is_visible and matches_filter(node)
                if visible is None or visible == is_visible:
                    yield node
                is_expanded = node.get(NODE_KEY) in expanded
                yield from iterate_nodes(node.get(CHILDREN_KEY) or [], is_visible and is_expanded)
        return iterate_nodes(self._props['nodes'])

    def _find_node_keys(self, node_keys: list[str] | None = None) -> set[str]:
        if node_keys is not None:
            return set(node_keys)
        NODE_KEY = self._props['node-key']
        return {node[NODE_KEY] for node in self.nodes() if NODE_KEY in node}

    def _displayed_contents(self, *, only_visible: bool) -> list:
        LABEL_KEY = self._props['label-key']
        nodes = self.nodes(visible=True if only_visible else None)
        return [*super()._displayed_contents(only_visible=only_visible),
                *(node[LABEL_KEY] for node in nodes if LABEL_KEY in node)]
