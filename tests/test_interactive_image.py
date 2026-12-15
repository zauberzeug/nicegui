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
        ui.button('Change', on_click=lambda: frame.update(data=jpeg(600, 400)))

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
    assert click_when_width(600) == pytest.approx((300, 200), abs=2)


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
            image.add_layer(content='<circle cx="100" cy="100" r="15" />')

    screen.open('/')
    screen.wait_for_js('document.querySelector("img").getBoundingClientRect().width', 256)
    root, img, svg, layer, caption = screen.selenium.execute_script('''
        const root = document.querySelector('.w-96');
        const box = (element) => {
            const {left, top, width, height} = element.getBoundingClientRect();
            return [left, top, width, height];
        };
        return [box(root), box(root.querySelector('img')), box(root.querySelector('svg')),
                box(root.querySelector('.nicegui-interactive-image-layer')), box(root.querySelector('.w-24'))];
    ''')
    assert root[2:] == pytest.approx([384, 293], abs=1)  # 256 x 144 px content, 64 px padding each side, caption below
    assert img[2:] == pytest.approx([256, 144], abs=1)  # 384px minus 2 * 64px padding, keeping the 16:9 ratio
    assert svg == pytest.approx(img, abs=1)  # the SVG overlay covers the image, not the padding
    assert layer == pytest.approx(img, abs=1)  # layers fill the image as well
    assert caption[0] == pytest.approx(img[0], abs=1)
    assert caption[1] == pytest.approx(img[1] + img[3], abs=1)  # elements inside the image are placed below it
    assert caption[2] == pytest.approx(96, abs=1)  # and keep their own width instead of being stretched


def test_without_explicit_size(screen: Screen):
    """https://github.com/zauberzeug/nicegui/issues/6608"""
    @ui.page('/')
    def page():
        ui.interactive_image(URL_PATH1, sanitize=False).classes('case-unsized')
        ui.interactive_image(URL_PATH1, sanitize=False).classes('case-max-width max-w-64')
        ui.interactive_image(URL_PATH1, sanitize=False).classes('case-max-height max-h-32')
        ui.interactive_image(URL_PATH1, sanitize=False).classes('case-both w-96 max-h-32')
        ui.interactive_image(URL_PATH1, sanitize=False).classes('case-hidden md:hidden w-64')

    screen.open('/')
    screen.wait_for_js('document.querySelector(".case-unsized img").getBoundingClientRect().width', 640)
    boxes = screen.selenium.execute_script('''
        const box = (selector) => {
            const {width, height} = document.querySelector(selector).getBoundingClientRect();
            return [width, height];
        };
        return {
            unsized: box('.case-unsized img'),
            maxWidth: box('.case-max-width img'),
            maxHeight: box('.case-max-height img'),
            both: box('.case-both img'),
            hiddenDisplay: getComputedStyle(document.querySelector('.case-hidden')).display,
        };
    ''')
    assert boxes['unsized'] == pytest.approx([640, 360], abs=1)  # images without size classes keep their natural size
    assert boxes['maxWidth'] == pytest.approx([256, 144], abs=1)
    assert boxes['maxHeight'] == pytest.approx([227.5, 128], abs=1)
    assert boxes['both'] == pytest.approx([384, 128], abs=1)  # max-height is not overflowed by the aspect ratio
    assert boxes['hiddenDisplay'] == 'none'  # display utility classes still work


def test_elements_inside_image(screen: Screen):
    """https://github.com/zauberzeug/nicegui/issues/6608"""
    @ui.page('/')
    def page():
        with ui.row():
            with ui.interactive_image(URL_PATH1, sanitize=False).classes('w-64 case-buttons'):
                ui.button('A').classes('button-a')
                ui.button('B').classes('button-b')
            image = ui.interactive_image(URL_PATH1, sanitize=False).classes('w-64 h-64 case-stretched')
            image.add_layer(content='<circle cx="100" cy="100" r="15" />')

    screen.open('/')
    screen.wait_for_js('document.querySelector(".case-buttons img").getBoundingClientRect().width', 256)
    data = screen.selenium.execute_script('''
        const box = (selector) => {
            const {left, top, width, height} = document.querySelector(selector).getBoundingClientRect();
            return [left, top, width, height];
        };
        return {
            image: box('.case-buttons img'),
            buttonA: box('.button-a'),
            buttonB: box('.button-b'),
            layer: box('.case-stretched .nicegui-interactive-image-layer'),
        };
    ''')
    assert data['image'][2:] == pytest.approx([256, 144], abs=1)
    assert data['buttonA'][2] < 60  # elements inside the image keep their natural width instead of being stretched
    assert data['buttonB'][2] < 60
    assert data['buttonA'][1] == pytest.approx(data['buttonB'][1], abs=1)  # and sit side by side
    assert data['buttonA'][0] + data['buttonA'][2] <= data['buttonB'][0] + 1
    assert data['layer'][2:] == pytest.approx([256, 256], abs=1)  # layers fill an image stretched to another ratio


def test_xss_sanitization(screen: Screen):
    @ui.page('/')
    def page():
        ui.interactive_image(size=(100, 100), content='<rect width="100" height="100" onclick="alert(\'XSS\')" />')

    screen.open('/')
    assert screen.find_all_by_tag('rect')[0].get_attribute('onclick') is None


def test_sanitize_none_raises():
    with pytest.raises(TypeError, match='`None` is no longer supported'):
        ui.interactive_image(URL_PATH1, sanitize=None)  # type: ignore[arg-type]
