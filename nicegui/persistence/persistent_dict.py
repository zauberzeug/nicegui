import abc
from typing import Any

from .. import observables


class PersistentDict(observables.ObservableDict[str, Any], abc.ABC):

    @abc.abstractmethod
    async def initialize(self) -> None:
        """Load initial data from the persistence layer."""

    @abc.abstractmethod
    def initialize_sync(self) -> None:
        """Load initial data from the persistence layer in a synchronous context."""

    def _load(self, data: dict) -> None:
        """Take over the loaded data without the change handler, which would only write the same data back."""
        dict.update(self, {key: self._observe(value) for key, value in data.items()})

    async def refresh_ttl(self) -> None:
        """Extend the lifetime of the data in the persistence layer, if it has one."""

    async def close(self) -> None:
        """Clean up the persistence layer."""
