from fastapi import Response

from nicegui import app, ui
from nicegui.testing import Screen


def test_quasar(screen: Screen):
    @ui.page('/')
    def page():
        ui.element('q-btn')

    screen.open('/')
    screen.find_by_tag('button')  # q-btn was resolved to Quasar's button component


def test_alternate_framework(screen: Screen):
    @app.get('/alternate-ui.js')
    def alternate_ui():
        return Response('''
            window.AlternateUI = {
                install(app) {
                    app.component('alt-button', Vue.defineComponent({template: '<button><slot></slot></button>'}));
                },
            };
        ''', media_type='text/javascript')

    app.config.vue_config_script += 'app.use(AlternateUI);'

    @ui.page('/')
    def page():
        ui.add_body_html('<script defer src="/alternate-ui.js"></script>')
        ui.element('alt-button')

    screen.open('/')
    screen.find_by_tag('button')  # alt-button was resolved to the registered component
