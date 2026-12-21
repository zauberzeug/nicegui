import shutil
import urllib.parse
from pathlib import Path

import pytest
from PIL import Image

from nicegui import app, ui
from nicegui.testing import Screen, User

example_file = Path(__file__).parent / '../examples/slideshow/slides/slide1.jpg'
example_data = ('data:image/png;base64,'
                'iVBORw0KGgoAAAANSUhEUgAAADAAAAAwCAYAAABXAvmHAAAABmJLR0QA/wD/AP+gvaeTAAAEHElEQVRo'
                'ge2ZXUxbZRjHf6enH3QtBQ7paIFlMO2AMXTGqZE40bCpiRdzF06Nsu3O6G68MH5MnYkk3vhx4cWCJppF'
                'lvgZ74wXbsZdLCYaQMeWUWM30EJZgVM+WtpS2uNFoQzTU3pKu2O0v8v38//Pe57ned8cKFOmTBk9EVR7'
                'vrxsRlJ6gR7AfdMUrWcC6EcWTnK4fSnbAKPqVEl5C3ipRMLypR54GUkBeCXbAEOOyUdKoahAjqp15DKg'
                '12eTDZdaRy4DN43p+1s55HTwVF0Vk/taNM3V3UCDxUStSWQ4HKPDXsFwOK5pvm4GTILADquZbslGPKUA'
                'sNdRwXg8wQ6rOe911NPo2UvKplXmYOcWM957Par9wrnL6xv2786qVbcT8EUTSOdH+Co4T//kLE0Xfgfg'
                'wcFRpPMjea+jm4GkohBaTuKxmhlaiNFoMZFS4Jf5KKHlZN7rqBeyEvPF7kYO11UBsKdyLUuGH2jjNV+Q'
                't0en8lpHtxN41RfkyUt+APYPjfJNcJ7v5TB7f77KJxOhvNfRzcDVaPpqM51Ick6O4DQbuTC7yMBClMml'
                '5bzX0bUOdNgtXAzHAGi3WRiOaKsBoGMa1cy/LY0Wi7IBvfl/GhCAJ+qq+HbPdgL7Whi8+5YN59zjsOLr'
                '9ODr9PB6s7OQbbOiuRI7jAa+7tjGAcmeaQtukLdNgsBHbfWZW2atSdS6rSqaDAjAp7saOSDZSSoKpwOz'
                'nJmcw7uYO3+/uL2W2+wVm9GpiiYD3ZKNg85KAI57A3w4vnHJv9Vq5o1mJ9FUCqMgYBLUS08haIqBY+4a'
                'AK5E4lyJxDnV4ub0rgaOuasRswgTgL7WeqwGA73XpjIPl2Ki6QQ6q6wAbDUb+fHO5kwZP+qu5qDTwaGL'
                'f64bf8RdTbdkYzgc492xGU40FS94V9F0Ai5L2q9kEunzyxz3BhhYiALwmLOSh24IbKfZyHseFykFnh0J'
                'kFBKczPRZMBqSA//eCLE894Ap/wyDw+NsZhMAWTiA+B9Tx21JpG+cZmf5haLKHk9mgysCp1bTmXaZhJJ'
                'vIvpq3HTSpq83V7BM65qAHrc1chdrchdrdjE9HbPNUjIXa2bV49GA6tC22yWTJsoCLhXPq3ZRHKlbW1O'
                'pWigxihSYxQzMWMxCNQYi1MLNAXxZ9fnuKOygkckO0+7qjgrR3hhWy0uc3qZ72bCAPwWjmd9mPvv28kW'
                '0UDfuMyJP4JFkK/RwAd/zfD4Vgd3OaycaW9c1/dDKMLn1+eAtQf7P1kN41gqe38haPqE4imF7sFR3hmb'
                'ZiyWIKEo+KJL9F6b4tFfx1jeINMMLcQYWIjijyU2JfpG/tMvsokSSSkAYVytJ5eB/hIoKQxBUdWiHsSy'
                'cHLlz0gP6T8lepD+xTQjvKnT/mXKlCmzAX8Dl7JCqRHaepQAAAAASUVORK5CYII=')


def test_base64_image(screen: Screen):
    @ui.page('/')
    def page():
        ui.image(example_data).style('width: 50px;')

    screen.open('/')
    image = screen.find_by_class('q-img__image')
    assert 'data:image/png;base64,iVB' in (image.get_attribute('src') or '')


def test_setting_local_file(screen: Screen):
    @ui.page('/')
    def page():
        ui.image(example_file)

    screen.open('/')
    image = screen.find_by_class('q-img__image')
    screen.should_load_image(image)


def test_binding_local_file(screen: Screen):
    images = {'one': example_file}

    @ui.page('/')
    def page():
        ui.image().bind_source_from(images, 'one')

    screen.open('/')
    image = screen.find_by_class('q-img__image')
    screen.should_load_image(image)


def test_set_source_with_local_file(screen: Screen):
    @ui.page('/')
    def page():
        ui.image().set_source(example_file)

    screen.open('/')
    image = screen.find_by_class('q-img__image')
    screen.should_load_image(image)


def test_removal_of_generated_routes(screen: Screen):
    @ui.page('/')
    def page():
        img = ui.image(example_file)
        ui.button('Slide 2', on_click=lambda: img.set_source(str(example_file).replace('slide1', 'slide2')))
        ui.button('Slide 3', on_click=lambda: img.set_source(str(example_file).replace('slide1', 'slide3')))

    screen.open('/')
    number_of_routes = len(app.routes)

    screen.click('Slide 2')
    screen.wait(0.5)
    assert len(app.routes) == number_of_routes

    screen.click('Slide 3')
    screen.wait(0.5)
    assert len(app.routes) == number_of_routes


def test_force_reload(screen: Screen):
    @ui.page('/')
    def page():
        img1 = ui.image(example_file)
        img2 = ui.image(example_data)

        ui.button('Reload 1', on_click=img1.force_reload)
        ui.button('Reload 2', on_click=img2.force_reload)

    screen.open('/')
    images = screen.find_all_by_class('q-img__image')
    screen.should_load_image(images[0])
    screen.should_load_image(images[1])

    screen.click('Reload 1')
    screen.wait(0.5)
    assert not screen.caplog.records

    screen.click('Reload 2')
    screen.wait(0.5)
    screen.assert_py_logger('WARNING', 'ui.image: force_reload() only works with network sources (not data URIs)')


def test_pil_image_cleanup(screen: Screen):
    temp_path_str = ''

    @ui.page('/')
    def page():
        nonlocal temp_path_str
        pil_img = Image.new('RGB', (100, 100), color='red')
        image = ui.image(pil_img)
        temp_path_str = str(image._temp_path)  # pylint: disable=protected-access  # store string, not the _TempPath
        assert Path(temp_path_str).exists()
        ui.button('Delete', on_click=image.delete)

    screen.open('/')
    image = screen.find_by_class('q-img__image')
    screen.should_load_image(image)

    screen.click('Delete')
    screen.wait_for(lambda: not Path(temp_path_str).exists())


@pytest.mark.parametrize('element_class', [ui.image, ui.video])
@pytest.mark.parametrize('filename', ['slide1.jpg', 'slide #1.jpg'])
@pytest.mark.parametrize('revoke', ['set_source', 'delete'])
@pytest.mark.parametrize('app_route', [False, True], ids=['elements_only', 'with_app_route'])
async def test_removal_of_generated_route(user: User, tmp_path: Path,
                                          element_class: type, filename: str, revoke: str, app_route: bool) -> None:
    file = tmp_path / filename
    shutil.copy(example_file, file)
    first: ui.image | ui.video
    second: ui.image | ui.video

    @ui.page('/')
    def page():
        nonlocal first, second
        first = element_class(file)
        second = element_class(file)
        if app_route:
            add_file = app.add_static_file if element_class is ui.image else app.add_media_file
            assert add_file(local_file=file) == first.props['src'], \
                'app.add_*_file should return the route shared with the elements'

    await user.open('/')
    url = first.props['src']
    assert second.props['src'] == url, 'elements showing the same file should share one route'
    assert (await user.http_client.get(url)).status_code == 200

    for element, status_code in [(first, 200), (second, 200 if app_route else 404)]:
        if revoke == 'set_source':
            element.set_source('https://example.com/x.png')
        else:
            element.delete()
        assert (await user.http_client.get(url)).status_code == status_code

    if app_route:
        app.remove_route(urllib.parse.unquote(url))
        assert (await user.http_client.get(url)).status_code == 404
