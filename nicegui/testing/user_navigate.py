from __future__ import annotations

from typing import TYPE_CHECKING
from urllib.parse import urljoin, urlparse

from nicegui import background_tasks
from nicegui.elements.sub_pages import SubPages
from nicegui.sub_pages_router import has_any_unresolved_path

if TYPE_CHECKING:
    from .user import User


class UserNavigate:

    def __init__(self, user: User) -> None:
        self.user = user

    def to(self, path: str) -> None:
        """Navigate to the given path."""
        if path.startswith('#'):
            # navigation to an element does not do anything in the user simulation (the whole content is always visible)
            return
        if self.user.client is not None:
            path = urljoin(self.user.client.sub_pages_router.current_path, path)  # like the browser
        background_tasks.create(self._open(path, clear_forward_history=True), name=f'navigate to {path}')

    def back(self) -> None:
        """Navigate back in the history."""
        if len(self.user.back_history) < 2:
            return
        current = self.user.back_history.pop()
        self.user.forward_history.append(current)
        target = self.user.back_history.pop()
        background_tasks.create(self._open(target, clear_forward_history=False), name=f'navigate back to {target}')

    def forward(self) -> None:
        """Navigate forward in the history."""
        if not self.user.forward_history:
            return
        target = self.user.forward_history.pop()
        background_tasks.create(self._open(target, clear_forward_history=False), name=f'navigate forward to {target}')

    def reload(self) -> None:
        """Reload the current page."""
        target = self.user.back_history.pop()
        background_tasks.create(self.user.open(target, clear_forward_history=False),
                                name=f'navigate reload to {target}')

    async def _open(self, path: str, *, clear_forward_history: bool) -> None:
        client = self.user.client
        parsed_url = urlparse(path)
        if (
            client is None or  # user is not yet on any page
            parsed_url.scheme or parsed_url.netloc or  # path is absolute URL
            not any(isinstance(el, SubPages) for el in client.layout.descendants())  # no SubPages in the layout
        ):
            await self.user.open(path, clear_forward_history=clear_forward_history)  # full page reload
            return

        router = client.sub_pages_router
        with client:
            await router._handle_open(path)  # pylint: disable=protected-access
        if has_any_unresolved_path(client) and router._other_page_builder_matches_path(path, client):  # pylint: disable=protected-access
            await self.user.open(path, clear_forward_history=clear_forward_history)  # fallback to full page reload
            return

        self.user.back_history.append(path)
        if clear_forward_history:
            self.user.forward_history.clear()
