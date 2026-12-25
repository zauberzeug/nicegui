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


@pytest.mark.parametrize('with_html', [False, True])  # an image copied from a web page comes with its HTML
def test_read_image(screen: Screen, with_html: bool):
    @ui.page('/')
    def page():
        async def read_image():
            image = await ui.clipboard.read_image()
            ui.label(f'Image size: {image.size if image else None}')
        ui.button('Read image', on_click=read_image)

    screen.open('/')
    screen.selenium.set_permissions('clipboard-read', 'granted')
    screen.selenium.set_permissions('clipboard-write', 'granted')
    error = screen.selenium.execute_async_script('''
        const [withHtml, done] = arguments;
        const canvas = new OffscreenCanvas(3, 2);
        canvas.getContext('2d');
        const html = withHtml ? {'text/html': new Blob(['<img src="image.png">'], {type: 'text/html'})} : {};
        navigator.clipboard.write([new ClipboardItem({...html, 'image/png': canvas.convertToBlob()})])
            .then(() => done(null), (error) => done(String(error)));
    ''', with_html)
    assert error is None, 'writing the image to the clipboard should succeed'

    screen.click('Read image')
    screen.should_contain('Image size: (3, 2)')
