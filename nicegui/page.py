from __future__ import annotations

import asyncio
import inspect
from collections.abc import Callable
from functools import wraps
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import Request, Response

from . import background_tasks, binding, core, helpers
from .client import Client, ClientConnectionTimeout
from .error import error_content
from .favicon import create_favicon_route
from .language import Language
from .logging import log

if TYPE_CHECKING:
    from .api_router import APIRouter


class page:

    def __init__(self,
                 path: str, *,
                 title: str | None = None,
                 viewport: str | None = None,
                 favicon: str | Path | None = None,
                 dark: bool | None = ...,  # type: ignore[assignment]
                 language: Language | None = ...,  # type: ignore[assignment]
                 response_timeout: float = 3.0,
                 reconnect_timeout: float | None = None,
                 markdown: bool | None = None,
                 sitemap: bool | dict = False,
                 api_router: APIRouter | None = None,
                 **kwargs: Any,
                 ) -> None:
        r"""Page

        This decorator marks a function to be a page builder.
        Each user accessing the given route will see a new instance of the page.
        This means it is private to the user and not shared with others.

        Notes:

        - The name of the decorated function is unused and can be anything.
        - The page route is determined by the ``path`` argument and registered globally.
        - The decorator only works for free functions and static methods.
          Instance methods or initializers would require a ``self`` argument, which the router cannot associate.
          See `our modularization example <https://github.com/zauberzeug/nicegui/tree/main/examples/modularization/>`_
          for strategies to structure your code.

        :param path: route of the new page (path must start with '/')
        :param title: optional page title
        :param viewport: optional viewport meta tag content
        :param favicon: optional path to a local image file, absolute ``http(s)://`` URL, data URL, inline SVG or emoji (default: ``None``, favicon of ``ui.run`` will be used)
        :param dark: whether to use Quasar's dark mode (defaults to ``dark`` argument of ``run`` command)
        :param language: language of the page, used for Quasar elements and the ``lang`` attribute of the ``html`` tag
            (defaults to ``language`` argument of ``run`` command, *updated in version 3.14.0*: can be ``None`` to omit the ``lang`` attribute)
        :param response_timeout: maximum time for the decorated function to build the page (default: 3.0 seconds)
        :param reconnect_timeout: maximum time the server waits for the browser to reconnect (defaults to ``reconnect_timeout`` argument of ``run`` command)
        :param markdown: whether to serve a Markdown representation when a client sends ``Accept: text/markdown``
            (experimental, defaults to ``markdown`` argument of ``run`` command, *added in version 3.11.0*)
        :param sitemap: whether the page should appear in ``/sitemap.xml``. Default: ``False``
            (NiceGUI does not enumerate page paths anywhere public by default, so opt-in preserves
            apps relying on unguessable URLs). Pass ``True`` to include with no metadata, or a dict like
            ``{'lastmod': '2026-05-14', 'changefreq': 'weekly', 'priority': 0.8}`` to attach metadata.
            Paths with ``{...}`` parameters raise a ``ValueError`` (no enumerator).
            Note: the path is recorded at decoration time and does *not* reflect a later
            ``app.include_router(router, prefix=...)``; behind an include-prefix, call
            ``app.sitemap.add('/full/prefixed/path', ...)`` explicitly instead.
        :param api_router: APIRouter instance to use, can be left ``None`` to use the default
        :param \*\*kwargs: additional keyword arguments passed to FastAPI's @app.get method
        """
        self._path = path
        self.title = title
        self.viewport = viewport
        self.favicon = favicon
        self.dark = dark
        self.language = language
        self.response_timeout = response_timeout
        self.kwargs = kwargs
        self.api_router = api_router or core.app.router
        self.reconnect_timeout = reconnect_timeout
        self.markdown = markdown
        self._endpoint: Callable[..., Any] | None = None
        self._resolved_path: str | None = None

        if sitemap is False:
            core.app.sitemap._remove_from_decorator(self.path)  # pylint: disable=protected-access
        elif sitemap is True:
            core.app.sitemap._add_from_decorator(self.path)  # pylint: disable=protected-access
        else:
            core.app.sitemap._add_from_decorator(self.path, **sitemap)  # pylint: disable=protected-access

        create_favicon_route(self.path, favicon, self.api_router)

    @property
    def path(self) -> str:
        """The path of the page including the prefixes of its routers and of ``app.include_router``."""
        if self._resolved_path is None and self._endpoint is not None:
            # the prefix of an included route never changes, so the path is looked up only until it is found
            self._resolved_path = next((route.path for route in core.app._iter_http_routes()  # pylint: disable=protected-access
                                        if route.endpoint is self._endpoint), None)
        return self._resolved_path or self.api_router.prefix + self._path

    def resolve_title(self) -> str:
        """Return the title of the page."""
        return self.title if self.title is not None else core.app.config.title

    def resolve_viewport(self) -> str:
        """Return the viewport of the page."""
        return self.viewport if self.viewport is not None else core.app.config.viewport

    def resolve_dark(self) -> bool | None:
        """Return whether the page should use dark mode."""
        return self.dark if self.dark is not ... else core.app.config.dark

    def resolve_language(self) -> Language | None:
        """Return the language of the page."""
        return self.language if self.language is not ... else core.app.config.language

    def resolve_reconnect_timeout(self) -> float:
        """Return the reconnect_timeout of the page."""
        return self.reconnect_timeout if self.reconnect_timeout is not None else core.app.config.reconnect_timeout

    def resolve_markdown(self) -> bool:
        """Return whether the page should serve Markdown when ``Accept: text/markdown`` is requested.

        *Added in version 3.11.0*
        """
        return self.markdown if self.markdown is not None else core.app.config.markdown

    def __call__(self, func: Callable[..., Any]) -> Callable[..., Any]:
        core.app.remove_route(self.path)  # make sure only the latest route definition is used

        if 'include_in_schema' not in self.kwargs:
            self.kwargs['include_in_schema'] = core.app.config.endpoint_documentation in {'page', 'all'}

        self._endpoint = self._wrap(func)
        self.api_router.get(self._path, **self.kwargs)(self._endpoint)
        Client.page_routes.pages[func] = self
        return func

    def _wrap(self, func: Callable[..., Any]) -> Callable[..., Any]:
        signature = inspect.signature(func)
        parameters_of_decorated_func = list(signature.parameters)

        def check_for_late_return_value(task: asyncio.Task) -> None:
            try:
                if task.result() is not None:
                    log.error(f'ignoring {task.result()}; '
                              'it was returned after the HTML had been delivered to the client')
            except asyncio.CancelledError:
                pass
            except ClientConnectionTimeout as e:
                log.debug('client connection timed out')
                e.client.delete()
            except Exception as e:
                core.app.handle_exception(e)

        def create_500_error_page(e: Exception, request: Request) -> Response:
            page_exception_handler = core.app._page_exception_handler  # pylint: disable=protected-access
            if page_exception_handler is None:
                raise e
            with Client(page(''), request=request) as error_client:
                # page exception handler
                if helpers.expects_arguments(page_exception_handler):
                    page_exception_handler(e)
                else:
                    page_exception_handler()

                # FastAPI exception handlers
                for key, handler in core.app.exception_handlers.items():
                    if key == 500 or (isinstance(key, type) and isinstance(e, key)):
                        result = handler(request, e)
                        if helpers.should_await(result):
                            name = getattr(handler, '__name__', handler)
                            background_tasks.create(result, name=f'exception handler {name}')

                # NiceGUI exception handlers
                core.app.handle_exception(e)

                return error_client.build_response(request, 500)

        def create_terminal_error_page(message: str, request: Request) -> Response:
            # The client is gone, so serving the normal page would only handshake-fail and reload-loop (#6126).
            # Serve a terminal error page through a fresh, alive client whose handshake succeeds.
            with Client(page(''), request=request) as error_client:
                error_content(500, message)
            return error_client.build_response(request, 500)

        @wraps(func)
        async def decorated(*dec_args, **dec_kwargs) -> Response:
            request = dec_kwargs['request']
            # cleaning up the keyword args so the signature is consistent with "func" again
            dec_kwargs = {k: v for k, v in dec_kwargs.items() if k in parameters_of_decorated_func}
            with Client(self, request=request) as client:
                if 'client' in parameters_of_decorated_func:
                    dec_kwargs['client'] = client
                try:
                    result = func(*dec_args, **dec_kwargs)
                except Exception as e:
                    return create_500_error_page(e, request)

            if helpers.should_await(result):
                async def wait_for_result() -> Response | None:
                    with client:
                        try:
                            return await result
                        except Exception as e:
                            client.handle_exception(e)
                            return create_500_error_page(e, request)
                task = background_tasks.create(wait_for_result(),
                                               name=f'wait for result of page "{client.page.path}"',
                                               handle_exceptions=False)
                task_wait_for_connection = background_tasks.create(
                    client._waiting_for_connection.wait(),  # pylint: disable=protected-access
                    name=f'wait for connection {client.page.path}',
                )
                done, _ = await asyncio.wait([
                    task,
                    task_wait_for_connection,
                ], timeout=self.response_timeout, return_when=asyncio.FIRST_COMPLETED)
                if not done:
                    task.cancel()
                    log.warning(f'Response for {client.page.path} not ready after {self.response_timeout} seconds')
                    client.delete()
                    return create_terminal_error_page(
                        f'The page took longer than the response_timeout of {self.response_timeout} seconds to build. '
                        'Await ui.context.client.connected() before long-running setup or increase response_timeout.',
                        request)
                task_wait_for_connection.cancel()
                if task.done():
                    if task.cancelled():
                        reason = ' because the client was deleted' if client.is_deleted \
                            else '; serving the elements created so far'
                        log.warning(f'Page building for {client.page.path} was cancelled{reason}')
                        result = None
                    else:
                        result = task.result()
                else:
                    result = None
                    task.add_done_callback(check_for_late_return_value)

            if client.is_deleted and not isinstance(result, Response):
                return create_terminal_error_page('The client was deleted while the page was being built.', request)

            if not await client.sub_pages_router._can_resolve_full_path(client):  # pylint: disable=protected-access
                log.warning(f'{request.url} not found')
                return client.build_response(request, 404)

            if isinstance(result, Response):  # if setup returns a response, we don't need to render the page
                return result
            binding._refresh_step()  # pylint: disable=protected-access
            return client.build_response(request, client.status_code)

        parameters = [p for p in signature.parameters.values() if p.name != 'client']
        # adding request as a parameter so we can pass it to the client in the decorated function
        if 'request' not in parameters_of_decorated_func:
            request = inspect.Parameter('request', inspect.Parameter.POSITIONAL_OR_KEYWORD, annotation=Request)
            parameters.insert(0, request)
        decorated.__signature__ = inspect.Signature(parameters)  # type: ignore[attr-defined]

        return decorated
