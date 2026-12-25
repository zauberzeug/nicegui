import pytest

from nicegui import ui
from nicegui.testing import Screen


def test_date(screen: Screen):
    @ui.page('/')
    def page():
        ui.date(value='2023-01-01')

    screen.open('/')
    screen.should_contain('Sun, Jan 1')

    screen.click('31')
    screen.should_contain('Tue, Jan 31')


def test_date_with_range(screen: Screen):
    @ui.page('/')
    def page():
        ui.date().props('range default-year-month=2023/01')

    screen.open('/')
    screen.click('16')
    screen.click('19')
    screen.should_contain('4 days')

    screen.click('25')
    screen.click('28')
    screen.should_contain('4 days')


def test_date_with_multi_selection(screen: Screen):
    @ui.page('/')
    def page():
        ui.date().props('multiple default-year-month=2023/01')

    screen.open('/')
    screen.click('16')
    screen.click('19')
    screen.should_contain('2 days')

    screen.click('25')
    screen.click('28')
    screen.should_contain('4 days')


def test_date_with_range_and_multi_selection(screen: Screen):
    @ui.page('/')
    def page():
        ui.date().props('range multiple default-year-month=2023/01')

    screen.open('/')
    screen.click('16')
    screen.click('19')
    screen.should_contain('4 days')

    screen.click('25')
    screen.click('28')
    screen.should_contain('8 days')


def test_date_with_filter(screen: Screen):
    @ui.page('/')
    def page():
        d = ui.date().props('''default-year-month=2023/01 :options="date => date <= '2023/01/15'"''')
        ui.label().bind_text_from(d, 'value')

    screen.open('/')
    screen.click('14')
    screen.should_contain('2023-01-14')
    screen.click('15')
    screen.should_contain('2023-01-15')
    screen.click('16')
    screen.should_not_contain('2023-01-16', duration=1.0)


@pytest.mark.usefixtures('slow_updates')  # a slow connection must not lose the first of several quick selections
def test_date_with_multi_selection_on_slow_connection(screen: Screen):
    values: list = []

    @ui.page('/')
    def page():
        d = ui.date().props('multiple default-year-month=2023/01')
        d.on_value_change(lambda e: values.append(e.value))

    screen.open('/')
    for day in ['16', '19', '25']:
        screen.click(day)
    screen.should_contain('3 days')
    screen.wait_for(lambda: values and values[-1] == ['2023-01-16', '2023-01-19', '2023-01-25'])


@pytest.mark.usefixtures('slow_updates')
def test_date_with_multiple_ranges_on_slow_connection(screen: Screen):
    values: list = []

    @ui.page('/')
    def page():
        d = ui.date().props('range multiple default-year-month=2023/01')
        d.on_value_change(lambda e: values.append(e.value))

    screen.open('/')
    for day in ['16', '19', '25', '28']:
        screen.click(day)
    screen.should_contain('8 days')
    screen.wait_for(lambda: values and values[-1] == [
        {'from': '2023-01-16', 'to': '2023-01-19'},
        {'from': '2023-01-25', 'to': '2023-01-28'},
    ])


def test_changing_value_in_change_handler(screen: Screen):
    @ui.page('/')
    def page():
        d = ui.date(on_change=lambda e: e.sender.set_value('2023-01-02'))
        d.props('default-year-month=2023/01')

    screen.open('/')
    screen.click('15')
    screen.wait(0.5)
    screen.should_contain('Mon, Jan 2')  # the client shows the value that the change handler set
    screen.should_not_contain('Jan 15')


@pytest.mark.usefixtures('slow_updates')  # the answer to a replaced value must not outrank the next click
def test_date_with_sorted_selection_on_slow_connection(screen: Screen):
    elements: list = []

    @ui.page('/')
    def page():
        d = ui.date(on_change=lambda e: e.sender.set_value(sorted(e.value or [])))
        d.props('multiple default-year-month=2023/01')
        elements.append(d)

    screen.open('/')
    for day in ['19', '16', '25']:
        screen.click(day)
    screen.should_contain('3 days')
    screen.wait_for(lambda: elements and sorted(elements[0].value) == ['2023-01-16', '2023-01-19', '2023-01-25'])
