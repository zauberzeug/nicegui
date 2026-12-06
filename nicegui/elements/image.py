from __future__ import annotations

import tempfile
import time
from contextlib import suppress
from pathlib import Path
from typing import Self

from .. import optional_features
from ..logging import log
from .mixins.source_element import SourceElement

with suppress(ImportError):
    from PIL.Image import Image as PIL_Image
    optional_features.register('pillow')


class Image(SourceElement, component='image.js'):
    PIL_CONVERT_FORMAT = 'PNG'

    def __init__(self, source: str | Path | PIL_Image = '') -> None:
        """Image

        Displays an image.
        This element is based on Quasar's `QImg <https://quasar.dev/vue-components/img>`_ component.

        :param source: the source of the image; can be a URL, local file path, a base64 string or a PIL image
        """
        super().__init__(source=source)

    @classmethod
    def from_pil(cls, pil_image: PIL_Image, *, image_format: str = 'PNG') -> Self:
        """Create an image from a PIL image with a specific image format.

        By default, PIL images are converted to the format given by the class attribute ``PIL_CONVERT_FORMAT``.
        This method sets the format for this image only, e.g. ``'JPEG'`` for photos.
        The format is also used when a new PIL image is passed to ``set_source`` later.

        *Added in version 4.2.0*

        :param pil_image: the PIL image
        :param image_format: the image format used to convert the PIL image (default: ``'PNG'``)
        """
        image = cls()
        image.PIL_CONVERT_FORMAT = image_format
        return image.set_source(pil_image)

    def set_source(self, source: str | Path | PIL_Image) -> Self:
        return super().set_source(source)

    def _set_props(self, source: str | Path | PIL_Image) -> None:
        if optional_features.has('pillow') and isinstance(source, PIL_Image):
            source = pil_to_tempfile(source, self.PIL_CONVERT_FORMAT)
        super()._set_props(source)

    def _render_markdown(self) -> str:
        return f'![]({self._props.get("src", "")})'

    def force_reload(self) -> None:
        """Force the image to reload from the source."""
        if self._props['src'].startswith('data:'):
            log.warning('ui.image: force_reload() only works with network sources (not data URIs)')
            return
        self._props['t'] = time.time()


def pil_to_tempfile(pil_image: PIL_Image, image_format: str) -> _TempPath:
    """Save a PIL image to a temporary file.

    :param pil_image: the PIL image
    :param image_format: the image format
    :return: the path to the temporary file (auto-deletes when dereferenced)
    """
    suffix = f'.{image_format.lower()}'
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as temp_file:
        pil_image.save(temp_file, image_format)
        return _TempPath(temp_file.name)


class _TempPath(type(Path())):  # type: ignore[misc]  # Path is not subclassable before Python 3.12
    """A Path subclass that deletes itself when garbage collected."""

    def __del__(self) -> None:
        self.unlink(missing_ok=True)
