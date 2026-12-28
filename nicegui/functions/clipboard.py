from __future__ import annotations

import io
import uuid
from contextlib import suppress

from .. import json, optional_features
from ..context import context
from ..logging import log
from .javascript import run_javascript

with suppress(ImportError):
    from PIL import Image as PIL_Image
    optional_features.register('pillow')

CHUNK_SIZE = 500_000  # stays below the default size limit for socket messages (1 MB)


async def read() -> str | None:
    """Read text from the clipboard.

    Note: This function only works in secure contexts (HTTPS or localhost).
    """
    result = await run_javascript('''
        if (navigator.clipboard) {
            return navigator.clipboard.readText()
        }
        else {
            console.error('Clipboard API is only available in secure contexts (HTTPS or localhost).')
        }
    ''')
    if result is None:
        log.warning('Clipboard API is only available in secure contexts (HTTPS or localhost).')
    return result


def write(text: str) -> None:
    """Write text to the clipboard.

    Note: This function only works in secure contexts (HTTPS or localhost).

    :param text: text to write
    """
    run_javascript(f'''
        if (navigator.clipboard) {{
            navigator.clipboard.writeText({json.dumps(text)})
        }}
        else {{
            console.error('Clipboard API is only available in secure contexts (HTTPS or localhost).')
        }}
    ''')


async def read_image(*, max_size: int = 10_000_000) -> PIL_Image.Image | None:
    """Read PIL images from the clipboard.

    Note: This function only works in secure contexts (HTTPS or localhost) and requires Pillow to be installed.

    *Added in version 2.10.0*

    *Updated in version 4.3.0: Images larger than 1 MB are supported.*

    :param max_size: maximum size of the image in bytes, a larger image raises a ``ValueError`` (default: 10 MB, *added in version 4.3.0*)
    """
    if not optional_features.has('pillow'):
        log.warning('Pillow is not installed, so we cannot read images from the clipboard.')
        return None
    client = context.client
    image = f'window["clipboard-image-{uuid.uuid4()}"]'  # keeps the image on the page while fetching it in chunks
    try:
        size = await client.run_javascript('''
            if (navigator.clipboard) {
                const items = await navigator.clipboard.read();
                for (const item of items) {
                    // an image copied from a web page also has an HTML type, which is listed first; Pillow cannot open SVGs
                    const type = item.types.find((t) => t.startsWith('image/') && t !== 'image/svg+xml');
                    if (type) return (IMAGE = await item.getType(type)).size;
                }
            }
            else {
                console.error('Clipboard API is only available in secure contexts (HTTPS or localhost).');
            }
        '''.replace('IMAGE', image), timeout=5)
        if not size:
            return None
        if size > max_size:
            raise ValueError(f'The clipboard image has {size} bytes, which exceeds the max_size of {max_size} bytes.')
        buffer = io.BytesIO()
        for start in range(0, size, CHUNK_SIZE):
            chunk = await client.run_javascript(f'return {image}.slice({start}, {start + CHUNK_SIZE});', timeout=5)
            if chunk is None:
                return None  # the client has been deleted
            if len(chunk) != min(CHUNK_SIZE, size - start):  # otherwise a manipulated client could exceed max_size
                raise RuntimeError('The browser sent an image chunk of unexpected size.')
            buffer.write(chunk)
    finally:
        client.run_javascript(f'delete {image};')
    buffer.seek(0)
    return PIL_Image.open(buffer)
