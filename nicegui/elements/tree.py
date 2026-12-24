from collections.abc import Iterator
from typing import Any, Literal, Self

from ..defaults import DEFAULT_PROP, resolve_defaults
from ..events import GenericEventArguments, Handler, ValueChangeEventArguments, handle_event
from .mixins.filter_element import FilterElement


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
                 ) -> None:
        """Tree

        Display hierarchical data using Quasar's `QTree <https://quasar.dev/vue-components/tree>`_ component.
        Updates can be pushed to the tree by updating ``.props['nodes']``.

        If using IDs, make sure they are unique within the whole tree.

        To use checkboxes and ``on_tick``, set the ``tick_strategy`` parameter to "leaf", "leaf-filtered" or "strict".

        :param nodes: hierarchical list of node objects
        :param node_key: property name of each node object that holds its unique id (default: "id")
        :param label_key: property name of each node object that holds its label (default: "label")
        :param children_key: property name of each node object that holds its list of children (default: "children")
        :param on_select: callback which is invoked when the node selection changes
        :param on_expand: callback which is invoked when the node expansion changes
        :param on_tick: callback which is invoked when a node is ticked or unticked
        :param tick_strategy: whether and how to use checkboxes ("leaf", "leaf-filtered" or "strict"; default: ``None``)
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
        self._client_values: dict[str, Any] = {}

        # https://github.com/zauberzeug/nicegui/issues/1385
        self._props.add_warning('default-expand-all',
                                'The prop "default-expand-all" is not supported by `ui.tree`. '
                                'Use ".expand()" instead.')

        def register_change_handlers(name: str, handlers: list[Handler]) -> None:
            def handle(e: GenericEventArguments) -> None:
                previous_value = self._props.get(name)
                client_value = list(e.args) if isinstance(e.args, list) else e.args
                try:
                    if self._props.get(name) != e.args:
                        with self._props.suspend_updates():
                            self._props[name] = e.args
                    args = ValueChangeEventArguments(sender=self, client=self.client,
                                                     value=e.args, previous_value=previous_value)
                    for handler in handlers:
                        handle_event(handler, args)
                finally:
                    if not self.is_deleted:
                        self._client_values[name] = client_value
                        if self._props.get(name) != client_value:
                            self.update()
            # apply the new prop immediately on the client so quick consecutive actions do not overwrite each other
            self.on(f'update:{name}', handle,
                    js_handler=f'(value) => {{ '
                               f'const el = mounted_app.elements[{self.id}]; '
                               f'if (el) el.props["{name}"] = value; '
                               f'emit(value); }}')
        register_change_handlers('selected', self._select_handlers)
        register_change_handlers('expanded', self._expand_handlers)
        register_change_handlers('ticked', self._tick_handlers)

    def on_select(self, callback: Handler[ValueChangeEventArguments[str | None]]) -> Self:
        """Add a callback to be invoked when the selection changes."""
        self._props.setdefault('selected', None)
        self._select_handlers.append(callback)
        return self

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
            return any(matches_filter(child) for child in node.get(CHILDREN_KEY, []))

        def iterate_nodes(nodes: list[dict], parent_is_visible: bool = True) -> Iterator[dict]:
            for node in nodes:
                is_visible = parent_is_visible and matches_filter(node)
                if visible is None or visible == is_visible:
                    yield node
                is_expanded = node.get(NODE_KEY) in expanded
                yield from iterate_nodes(node.get(CHILDREN_KEY, []), is_visible and is_expanded)
        return iterate_nodes(self._props['nodes'])

    def _to_dict(self) -> dict[str, Any]:
        dict_ = super()._to_dict()
        for name, client_value in list(self._client_values.items()):
            if self._props.get(name) == client_value and not self.is_ignoring_events:
                dict_.setdefault('preserved_props', []).append(name)
            else:
                del self._client_values[name]  # the client is about to show the new value
        return dict_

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
