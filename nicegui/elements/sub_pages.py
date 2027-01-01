import asyncio
import re
from collections.abc import Callable
from typing import Any, Self
from urllib.parse import unquote, urlsplit

from starlette.datastructures import QueryParams

from .. import background_tasks, helpers, json
from ..context import context
from ..element import Element
from ..elements.label import Label
from ..logging import log
from ..page_arguments import PageArguments, RouteMatch, builder_annotations


class SubPages(Element, component='sub_pages.js', default_classes='nicegui-sub-pages'):

    def __init__(self,
                 routes: dict[str, Callable] | None = None,
                 *,
                 root_path: str | None = None,
                 data: dict[str, Any] | None = None,
                 show_404: bool = True,
                 ) -> None:
        """Create a container for client-side routing within a page.

        Provides URL-based navigation between different views to build single page applications (SPAs).
        Routes are defined as path patterns mapping to page builder functions.
        Path parameters like "/user/{id}" are extracted and passed to the builder function.
        Only single-segment "{name}" parameters are supported (not Starlette-style converters like "{name:path}");
        for wildcard routing use ``show_404=False`` and read ``PageArguments.remaining_path``.

        *Added in version 2.22.0*

        :param routes: dictionary mapping path patterns to page builder functions
        :param root_path: path prefix to strip from incoming paths; paths outside it are not handled
            (ignored by nested ``ui.sub_pages`` elements)
        :param data: arbitrary data passed to all page builder functions
        :param show_404: whether to show a 404 error message if the full path could not be consumed
            (can be useful for dynamically created nested sub pages) (default: ``True``)
        """
        routes = routes or {}
        for path in routes:
            SubPages._validate_route(path)  # NOTE: must not touch self, the element is not registered yet
        super().__init__()
        self._router = context.client.sub_pages_router
        self._routes = routes
        parent_sub_pages_element = next((el for el in self.ancestors() if isinstance(el, SubPages)), None)
        self._rendered_path = ''
        if parent_sub_pages_element:
            root_path = parent_sub_pages_element._rendered_path
        self._root_path = (root_path or '').rstrip('/')
        self._data = data or {}
        self._match: RouteMatch | None = None
        self._active_tasks: set[asyncio.Task] = set()
        self._404_enabled = show_404
        self._404_elements: list[Element] = []
        self._error_rendered = False
        self.has_404 = False
        if parent_sub_pages_element is not None and parent_sub_pages_element.has_404:
            parent_sub_pages_element._retract_404()
        self._show()

    def add(self, path: str, page: Callable) -> Self:
        """Add a new route.

        :param path: path pattern to match (e.g., "/user/{id}" for parameterized routes)
        :param page: function to call when this path is accessed
        :return: self for method chaining
        """
        self._validate_route(path)
        self._routes[path] = page
        self._show()
        return self

    def refresh(self) -> None:
        """Rebuild this sub pages element.

        *Added in version 3.1.0*
        """
        self._reset_match()
        self._show()

    def _show(self) -> None:
        """Display the page matching the current URL path."""
        self._error_rendered = False
        match = self._find_matching_path()
        has_nested_sub_pages = any(isinstance(el, SubPages) for el in self.descendants())
        # if path and query params are the same, only update fragment without re-rendering
        if (
            # pylint: disable=too-many-boolean-expressions
            match is not None and
            self._match is not None and
            match.path == self._match.path and
            (self._match.remaining_path == match.remaining_path or has_nested_sub_pages or self._404_enabled) and
            not self._required_query_params_changed(match)
        ):
            # Even though our matched path is the same, the remaining path might still require us to handle 404 (if we are the last sub pages element)
            if match.remaining_path and not has_nested_sub_pages:
                self._set_match(None)
            else:
                self._handle_scrolling(match, behavior='smooth')
                self._set_match(match)
        else:
            self._cancel_active_tasks()
            with self.clear():
                if match is not None and self._render_page(match) and not self._has_unconsumed_path(match):
                    self._set_match(match)
                else:
                    self._set_match(None)

    def _render_page(self, match: RouteMatch) -> bool:
        self._rendered_path = f'{self._root_path}{match.path}'
        try:
            kwargs = PageArguments.build_kwargs(match, self, self._data)
            result = match.builder(**kwargs)
        except Exception as e:
            self.clear()  # clear partial content created before the exception
            self._render_error(e)
            self._error_rendered = True
            self.client.handle_exception(e)
            return True

        self._handle_scrolling(match, behavior='instant')
        if helpers.should_await(result):
            task = background_tasks.create(result, name=f'building sub_page {match.pattern}', context=self)
            self._active_tasks.add(task)
            task.add_done_callback(self._handle_builder_done)
        return True

    def _handle_builder_done(self, task: asyncio.Task) -> None:
        if task not in self._active_tasks:  # superseded by a newer render
            return
        self._active_tasks.discard(task)
        if task.cancelled() or self.is_deleted or self._active_tasks or self._error_rendered \
                or not (self.has_404 and self._404_enabled):
            return
        children = list(self.default_slot.children)
        if not self._404_elements or any(element not in children for element in self._404_elements):
            return  # the 404 is gone (e.g. the container was cleared), so there is nothing to protect
        for element in children:  # the 404 stood: drop what the builder left below it
            if element not in self._404_elements:
                element.delete()

    def _render_404(self) -> None:
        """Display a 404 error message for unmatched routes."""
        Label(f'404: sub page {self._router.current_path} not found')

    def _render_error(self, _: Exception) -> None:  # exception is exposed for debugging scenarios via inheritance
        msg = f'sub page {self._router.current_path} produced an error'
        Label(f'500: {msg}')
        log.error(msg, exc_info=True)

    def _set_match(self, match: RouteMatch | None) -> None:
        self._match = match
        self.has_404 = match is None
        self._404_elements = []
        if self.has_404 and self._404_enabled and not self._error_rendered:  # a rendered error tells more than a 404
            if not self._active_tasks:  # a builder which is still running keeps the content it has already created
                self.clear()
            index = len(self.default_slot.children)
            with self:
                self._render_404()
            self._404_elements = self.default_slot.children[index:]  # the elements to delete when the 404 is retracted

    def _retract_404(self) -> None:
        """Withdraw a 404 because a nested sub pages element has appeared to consume the remaining path."""
        match = self._find_matching_path()
        if match is not None:  # a 404 which is due to no route matching at all stands
            for element in self._404_elements:
                if not element.is_deleted:
                    element.delete()
            self._set_match(match)

    def _has_unconsumed_path(self, match: RouteMatch) -> bool:
        """Check if the match leaves a remaining path which no nested sub pages element can consume."""
        return bool(match.remaining_path) and not any(isinstance(el, SubPages) for el in self.descendants())

    def _reset_match(self) -> None:
        self._match = None

    def _find_matching_path(self) -> RouteMatch | None:
        url = urlsplit(self._router.current_path)
        url_path = unquote(url.path)  # like the server, match the decoded path so that "John%20Doe" becomes "John Doe"
        if self._root_path and url_path != self._root_path and not url_path.startswith(self._root_path + '/'):
            return None  # paths outside our root_path are not ours to handle (see #6385)
        relative_path = '/' + url_path[len(self._root_path):].strip('/')
        query_params = QueryParams(url.query)
        segments = relative_path.split('/')
        while segments:
            path = '/'.join(segments) or '/'
            for route, builder in self._routes.items():
                parameters = self._match_path(route.rstrip('/') or route, path)  # the path has no trailing slash
                if parameters is not None:
                    return RouteMatch(
                        path=path,
                        pattern=route,
                        builder=builder,
                        parameters=parameters,
                        query_params=query_params,
                        fragment=url.fragment,
                        remaining_path=relative_path[len(path):],
                    )
            segments.pop()
        return None

    @staticmethod
    def _validate_route(path: str) -> None:
        parameters = re.findall(r'\{(.*?)\}', path)
        for parameter in parameters:
            if not parameter.isidentifier():
                raise ValueError(
                    f'Invalid route "{path}": the parameter "{{{parameter}}}" is not supported. '
                    'ui.sub_pages only supports single-segment "{name}" parameters that are valid Python identifiers, '
                    'not Starlette-style converters like "{name:path}". '
                    'For wildcard routing, use show_404=False and read PageArguments.remaining_path '
                    '(see https://nicegui.io/documentation/sub_pages).'
                )
        if len(set(parameters)) != len(parameters):
            raise ValueError(f'Invalid route "{path}": parameter names must be unique.')

    @staticmethod
    def _match_path(pattern: str, path: str) -> dict[str, str] | None:
        if '{' not in pattern:
            return {} if pattern == path else None

        regex_pattern = re.sub(r'\\{(.*?)\\}', r'(?P<\1>[^/]+)', re.escape(pattern))

        regex_match = re.match(f'^{regex_pattern}$', path)
        return regex_match.groupdict() if regex_match else None

    def _handle_delete(self) -> None:
        self._cancel_active_tasks()  # stop pending builders so they don't touch the deleted client
        super()._handle_delete()

    def _cancel_active_tasks(self) -> None:
        for task in self._active_tasks:
            task.cancel()
        self._active_tasks.clear()

    def _handle_scrolling(self, match: RouteMatch, *, behavior: str) -> None:
        if match.fragment:
            self._scroll_to_fragment(match.fragment, behavior=behavior)
        elif not self._router.is_initial_request:  # the initial path has no fragment; to not interfere with later fragment scrolling, we skip scrolling to top
            self._scroll_to_top(behavior=behavior)

    def _scroll_to_fragment(self, fragment: str, *, behavior: str) -> None:
        names = [fragment, unquote(fragment)]  # like the browser, also try the decoded fragment
        self.client.run_javascript(f'''
            requestAnimationFrame(() => {{
                const names = {json.dumps(names)};
                const el = names
                    .map((name) => document.getElementById(name) || document.querySelector("a[name=" + JSON.stringify(name) + "]"))
                    .find(Boolean);
                el?.scrollIntoView({{ behavior: "{behavior}" }});
            }});
        ''')

    def _scroll_to_top(self, *, behavior: str) -> None:
        self.client.run_javascript(f'''
            requestAnimationFrame(() => {{ window.scrollTo({{top: 0, left: 0, behavior: "{behavior}"}}); }});
        ''')

    def _required_query_params_changed(self, route_match: RouteMatch) -> bool:
        if self._match is None:
            return True
        current_params = route_match.query_params
        previous_params = self._match.query_params
        for name, annotation in builder_annotations(route_match.builder).items():
            if annotation is PageArguments:
                return current_params != previous_params
            if current_params.get(name) != previous_params.get(name):
                return True
        return False
