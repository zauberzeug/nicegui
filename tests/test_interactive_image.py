import asyncio
import io
import struct
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from fastapi.responses import StreamingResponse
from PIL import Image
from selenium.webdriver.common.action_chains import ActionChains

from nicegui import app, ui
from nicegui.testing import Screen

URL_PATH1 = '/test1.jpg'
URL_PATH2 = '/test2.jpg'


@pytest.fixture(autouse=True)
def provide_image_files(nicegui_reset_globals):
    app.add_static_file(local_file=Path(__file__).parent / 'media' / 'test1.jpg', url_path=URL_PATH1)
    app.add_static_file(local_file=Path(__file__).parent / 'media' / 'test2.jpg', url_path=URL_PATH2)


def test_set_source_in_tab(screen: Screen):
    """https://github.com/zauberzeug/nicegui/issues/488"""
    @ui.page('/')
    async def page():
        with ui.tabs() as tabs:
            ui.tab('A')
            ui.tab('B')
        with ui.tab_panels(tabs, value='A'):
            with ui.tab_panel('A'):
                ui.label('Tab A')
                img = ui.interactive_image()
            with ui.tab_panel('B'):
                ui.label('Tab B')
        await ui.context.client.connected()
        img.set_source(URL_PATH1)

    screen.open('/')
    screen.wait_for(lambda: (screen.find_by_tag('img').get_attribute('src') or '').endswith(URL_PATH1))
    screen.click('B')
    screen.wait(0.5)
    screen.click('A')
    assert (screen.find_by_tag('img').get_attribute('src') or '').endswith(URL_PATH1)


@pytest.mark.parametrize('cross', [True, False])
def test_with_cross(screen: Screen, cross: bool):
    @ui.page('/')
    def page():
        ui.interactive_image(URL_PATH1, content='<circle cx="100" cy="100" r="15" />', cross=cross, sanitize=False)

    screen.open('/')
    screen.find_by_tag('svg')
    with screen.implicitly_wait(0.5):
        assert len(screen.find_all_by_tag('line')) == (2 if cross else 0)
        assert len(screen.find_all_by_tag('circle')) == 1


def test_replace_interactive_image(screen: Screen):
    @ui.page('/')
    def page():
        with ui.row() as container:
            ui.interactive_image(URL_PATH1)

        def replace():
            with container.clear():
                ui.interactive_image(URL_PATH2)
        ui.button('Replace', on_click=replace)

    screen.open('/')
    assert (screen.find_by_tag('img').get_attribute('src') or '').endswith(URL_PATH1)
    screen.click('Replace')
    screen.wait_for(lambda: (screen.find_by_tag('img').get_attribute('src') or '').endswith(URL_PATH2))


@pytest.mark.parametrize('cross', [True, False])
def test_mousemove_event(screen: Screen, cross: bool):
    counter = {'value': 0}
    ii: ui.interactive_image

    @ui.page('/')
    def page():
        nonlocal ii
        ii = ui.interactive_image(URL_PATH1, cross=cross, events=['mousemove'],
                                  on_mouse=lambda: counter.update(value=counter['value'] + 1))

    screen.open('/')
    element = screen.find_element(ii)
    ActionChains(screen.selenium) \
        .move_to_element_with_offset(element, 0, 0) \
        .pause(0.5) \
        .move_by_offset(10, 10) \
        .pause(0.5) \
        .perform()
    assert counter['value'] > 0


def test_loaded_event(screen: Screen):
    @ui.page('/')
    def page():
        ii = ui.interactive_image(URL_PATH1)
        ii.on('loaded', lambda e: ui.label(f'loaded {e.args["source"]}'))
        ui.button('Change Source', on_click=lambda: ii.set_source(URL_PATH2))

    screen.open('/')
    screen.click('Change Source')
    screen.should_contain(URL_PATH2)
    assert (screen.find_by_tag('img').get_attribute('src') or '').endswith(URL_PATH2)


def test_add_layer(screen: Screen):
    @ui.page('/')
    def page():
        ii = ui.interactive_image(
            URL_PATH1, content='<rect x="0" y="0" width="100" height="100" fill="red" />', sanitize=False)
        ii.add_layer(content='<circle cx="100" cy="100" r="15" />')

    screen.open('/')
    screen.find_by_tag('svg')
    with screen.implicitly_wait(0.5):
        assert len(screen.find_all_by_tag('rect')) == 1
        assert len(screen.find_all_by_tag('circle')) == 1


def test_resync_on_stream_resolution_change(screen: Screen):
    """https://github.com/zauberzeug/nicegui/issues/6122"""
    def jpeg(width: int, height: int) -> bytes:
        buffer = io.BytesIO()
        Image.new('RGB', (width, height)).save(buffer, format='JPEG')
        data = buffer.getvalue()
        # Browsers won't paint a multipart frame until enough bytes have arrived, so a tiny JPEG can stall.
        # Bulk it up by inserting a JPEG comment segment (0xFFFE marker + 2-byte length) padded with spaces after the SOI marker.
        return data[:2] + b'\xff\xfe' + struct.pack('>H', 40_002) + b' ' * 40_000 + data[2:]

    frame = {'data': jpeg(300, 200)}
    clicks = []

    async def generate() -> AsyncGenerator[bytes, None]:
        for _ in range(600):
            yield b'--frame\r\nContent-Type: image/jpeg\r\n\r\n' + frame['data'] + b'\r\n'
            await asyncio.sleep(0.05)

    @app.get('/stream')
    def stream():
        return StreamingResponse(generate(), media_type='multipart/x-mixed-replace; boundary=frame')

    @ui.page('/')
    def page():
        ui.interactive_image('/stream', events=['mousedown'], on_mouse=lambda e: clicks.append((e.image_x, e.image_y)))
        # NOTE: the image must fit into the viewport, because WebDriver clicks the center of its visible part
        ui.button('Change', on_click=lambda: frame.update(data=jpeg(450, 300)))

    screen.open('/')

    def click_when_width(width: int):
        for _ in range(100):
            if screen.selenium.execute_script('return document.querySelector("img").naturalWidth') == width:
                break
            screen.wait(0.1)
        ActionChains(screen.selenium).move_to_element(screen.find_by_tag('img')).click().perform()
        screen.wait(0.5)
        return clicks[-1]

    assert click_when_width(300) == pytest.approx((150, 100), abs=2)
    screen.click('Change')  # the <img> resolution changes in place, without firing a new "load" event
    assert click_when_width(450) == pytest.approx((225, 150), abs=2)


@pytest.mark.parametrize('size', [None, (640, 360)], ids=['image', 'size'])
def test_with_padding(screen: Screen, size: tuple[float, float] | None):
    """https://github.com/zauberzeug/nicegui/issues/6608"""
    @ui.page('/')
    def page():
        with ui.row():
            image = ui.interactive_image('' if size else URL_PATH1, size=size, sanitize=False,
                                         content='<rect x="0" y="0" width="10" height="10" />').classes('w-96 p-16')
            with image:
                ui.label('caption').classes('w-24')
                ui.interactive_image(URL_PATH1).classes('w-8')
            image.add_layer(content='<circle cx="100" cy="100" r="15" />')
            stretched_image = ui.interactive_image(URL_PATH1).classes('w-64 h-64')
            stretched_image.add_layer(content='<circle cx="100" cy="100" r="15" />')

    screen.open('/')
    screen.wait_for_js('document.querySelector(".w-96 > img").getBoundingClientRect().height', 144)
    screen.wait_for_js('document.querySelector(".w-8 > img").getBoundingClientRect().height', 18)
    root, img, svg, layer, caption, stretched_layer = screen.selenium.execute_script('''
        const root = document.querySelector('.w-96');
        const box = (element) => {
            const {left, top, width, height} = element.getBoundingClientRect();
            return [left, top, width, height];
        };
        return [box(root), box(root.querySelector('img')), box(root.querySelector('svg')),
                box(root.querySelector('.nicegui-interactive-image-layer')), box(root.querySelector('.w-24')),
                box(document.querySelector('.h-64 > .nicegui-interactive-image-layer'))];
    ''')
    assert root[2:] == pytest.approx([384, 311], abs=1)  # 256 x 144 px image, 64 px padding, other elements below
    assert img[2:] == pytest.approx([256, 144], abs=1)  # 384px minus 2 * 64px padding, keeping the 16:9 ratio
    assert svg == pytest.approx(img, abs=1)  # the SVG overlay covers the image, not the padding or the nested image
    assert layer == pytest.approx(img, abs=1)  # layers fill the image as well
    assert caption[0] == pytest.approx(img[0], abs=1)
    assert caption[1] == pytest.approx(img[1] + img[3], abs=1)  # elements inside the image are placed below it
    assert caption[2] == pytest.approx(96, abs=1)  # and keep their own width instead of being stretched
    assert stretched_layer[2:] == pytest.approx([256, 256], abs=1)  # layers fill an image stretched to another ratio


def test_xss_sanitization(screen: Screen):
    @ui.page('/')
    def page():
        ui.interactive_image(size=(100, 100), content='<rect width="100" height="100" onclick="alert(\'XSS\')" />')

    screen.open('/')
    assert screen.find_all_by_tag('rect')[0].get_attribute('onclick') is None


def test_sanitize_none_raises():
    with pytest.raises(TypeError, match='`None` is no longer supported'):
        ui.interactive_image(URL_PATH1, sanitize=None)  # type: ignore[arg-type]
