import pytest

from nicegui import ui
from nicegui.testing import Screen


def test_clipboard(screen: Screen):
    @ui.page('/')
    def page():
        ui.button('Copy to clipboard', on_click=lambda: ui.clipboard.write('Hello, World!'))

        async def read_clipboard():
            ui.notify(f'Clipboard: {await ui.clipboard.read()}')
        ui.button('Read from clipboard', on_click=read_clipboard)

    screen.open('/')
    screen.selenium.set_permissions('clipboard-read', 'granted')
    screen.selenium.set_permissions('clipboard-write', 'granted')

    screen.click('Copy to clipboard')
    screen.wait_for_js('navigator.clipboard.readText()', 'Hello, World!')

    screen.click('Read from clipboard')
    screen.should_contain('Clipboard: Hello, World!')


@pytest.mark.parametrize('size, with_html', [
    (10, False),
    (10, True),  # an image copied from a web page comes with its HTML
    (800, False),  # more than 1 MB, so it does not fit into a single socket message
])
def test_read_image(screen: Screen, size: int, with_html: bool):
    @ui.page('/')
    def page():
        async def read_image(**kwargs):
            try:
                image = await ui.clipboard.read_image(**kwargs)
                assert image is not None
                image.load()  # decode the whole image, not only its header
                ui.label(f'Image size: {image.size}')
            except ValueError as e:
                ui.label(str(e))
        ui.button('Read image', on_click=read_image)
        ui.button('Exceed limit', on_click=lambda: read_image(max_size=50))

    screen.open('/')
    screen.selenium.set_permissions('clipboard-read', 'granted')
    screen.selenium.set_permissions('clipboard-write', 'granted')
    error = screen.selenium.execute_async_script('''
        const [size, withHtml, done] = arguments;
        const canvas = new OffscreenCanvas(size, size);
        const noise = Uint8ClampedArray.from({length: 4 * size * size}, (_, i) => i % 4 === 3 ? 255 : 256 * Math.random());
        canvas.getContext('2d').putImageData(new ImageData(noise, size), 0, 0);
        const html = withHtml ? {'text/html': new Blob(['<img src="image.png">'], {type: 'text/html'})} : {};
        navigator.clipboard.write([new ClipboardItem({...html, 'image/png': canvas.convertToBlob()})])
            .then(() => done(null), (error) => done(String(error)));
    ''', size, with_html)
    assert error is None, 'writing the image to the clipboard should succeed'

    screen.click('Read image')
    screen.should_contain(f'Image size: ({size}, {size})')

    screen.click('Exceed limit')
    screen.should_contain('exceeds the max_size of 50 bytes')
