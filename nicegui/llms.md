# NiceGUI – LLM Reference

Concise, opinionated guide for AI assistants working with NiceGUI.
The single most important rule: **everything is Python**. Reach for `ui.*` before CSS, Quasar, or JavaScript.

**Where this file lives:** it ships with the `nicegui` PyPI package as `nicegui/llms.md`, so the copy bundled with the user's installed version matches the API they actually have. For the current `main`, fetch <https://nicegui.io/llms.txt>.

**Fetching docs:** Every page on <https://nicegui.io> returns Markdown when requested with Accept: text/markdown. Commonly used AI agents (Claude, ChatGPT, GPTBot, Perplexity, Gemini, etc.) also receive Markdown via User-Agent detection, so most tools can read the documentation without parsing HTML. If you need to pull documentation related to a specific function or implementation family, use your `web_fetch` tool on the page that semantically matches, e.g. `https://nicegui.io/documentation/section_text_elements`, `https://nicegui.io/documentation/label`, `https://nicegui.io/documentation/section_testing`, `https://nicegui.io/documentation/user`, and it will return formatted documentation.

---

## Architecture

- **Backend-first**: All UI logic lives in Python. The framework handles web details automatically.
- **Stack**: Python/FastAPI backend → WebSocket (socket.io) → Vue 3 / Quasar frontend
- **Single worker**: One uvicorn worker with full async support; no multiprocessing needed. `workers > 1` and `WEB_CONCURRENCY > 1` raise a `ValueError`.
- **Outbox**: UI updates are accumulated and sent in batches to the client over the persistent WebSocket.
- **Element lifecycle**: Python `Element` objects mirror Vue components on the client. Creating an element registers it immediately; calling `.update()` pushes changes.

---

## Mental Models — The "Why" Behind NiceGUI

Understanding these mental models prevents the most common LLM mistakes. They explain _why_ the API is shaped the way it is.

### 1. There is no virtual DOM — understand what "rebuilding" costs

React and similar frameworks diff a virtual DOM and patch only what changed. NiceGUI has no such diffing. When you delete and recreate elements, NiceGUI literally destroys Vue components on the client and creates new ones. This means:

- Rebuilding a subtree loses focus, scroll position, animation state, and any client-side state
- Use `@ui.refreshable` for sections that need to update — it handles clearing and rebuilding safely
- For simple value changes, update **in place** via bindings or `.set_text()` / `.set_value()` instead of recreating elements

```python
# BAD: destroys and recreates on every data change
def show_count():
    container.clear()
    ui.label(f'Count: {count}')

# GOOD: updates the existing element in place
label = ui.label('Count: 0')
# then: label.set_text(f'Count: {count}') or bind_text_from
```

### 2. Module-level state is shared across ALL users

NiceGUI runs as a single Python process. Module-level variables are shared between every connected browser tab and every user. This is the most common source of subtle multi-user bugs:

```python
# BUG: all users see the same data, last writer wins
items = []

@ui.page('/')
def index():
    ui.button('Add', on_click=lambda: items.append('x'))  # shared!
    ui.label(str(items))

# CORRECT: per-user state in app.storage or local variables inside @ui.page
@ui.page('/')
def index():
    items = []  # local to this page invocation = per user
    # or: app.storage.user['items'] for persistence across reloads
```

### 3. `@ui.page` creates a new Python scope per visitor — but only once per page load

Each time a user navigates to a `@ui.page` route, the decorated function runs exactly once, building the page. It is **not** called again on state changes. All subsequent UI updates happen through:

- Bindings (automatic)
- `@ui.refreshable` (explicit rebuild of a subtree)
- Direct element mutation (`.set_text()`, `.visible = False`, etc.)
- Timers

Understanding this prevents the mistake of trying to "re-run the page function" to update the UI.

### 4. The slot stack — why context managers place elements automatically

When you write `with ui.row(): ui.label('x')`, the label automatically becomes a child of the row. This works via a task-local slot stack:

- `with element:` pushes the element's default slot onto the stack
- Any element created inside the `with` block is registered as a child of that slot
- `__exit__` pops the slot off the stack

Consequence: **element creation order matters**, and you cannot place an element in a different parent after creation. If you need to move elements, delete and recreate them (within a `@ui.refreshable`).

```python
row = ui.row()
# Too late to add to row here without entering its context:
with row:
    ui.label('This works')
# ui.label('This would go to page root, NOT inside row')
```

### 5. The binding system is push-and-pull

NiceGUI bindings use two complementary mechanisms:

- **Push**: assigning to a `BindableProperty` (the descriptor used on element attributes like `value`, `text`, `visible`) propagates synchronously through all linked bindings immediately.
- **Pull**: a refresh loop runs every `binding_refresh_interval` (default 0.1s) and re-checks `active_links` — this is what makes bindings work against plain `dict` keys and ordinary object attributes that have no setter to hook into.

In practice:

- Binding a `ui.input` value to a plain dataclass attribute → the refresh loop picks up changes (~100ms)
- Binding between two NiceGUI elements (both use `BindableProperty`) → propagation is synchronous
- You usually don't need to call `.update()` after a bound assignment; either the descriptor or the refresh loop handles it
- Bindings work on any Python object — no special base class required

### 6. Why Python-first is a hard rule, not just style

When you bypass NiceGUI's Python API and manipulate the DOM directly via JavaScript:

- NiceGUI's Python-side model diverges from the client DOM (they are out of sync)
- The next time NiceGUI sends an update for that element, it overwrites your JS change
- Bindings and refreshables don't know about changes made outside the Python model

Use `ui.run_javascript()` only for things that are truly impossible via the Python API (e.g., reading `window.innerWidth`). Never use it to style, show/hide, or update content.

### 7. Async in NiceGUI: the event loop is shared

NiceGUI runs in a single asyncio event loop. Every page, every user, every timer shares it. Blocking the loop (with `time.sleep()`, `requests.get()`, heavy CPU work) freezes the **entire application** for all users. Rules:

- All I/O must be async (`httpx2`, `aiofiles`, `asyncio.sleep()`) — or wrap a blocking call with `await run.io_bound(fn, *args)`, which runs it in a thread
- CPU-heavy work must leave the event loop: `await run.cpu_bound(fn, *args)` runs it in a separate process (arguments and return value must be picklable)
- `run.io_bound` / `run.cpu_bound` come from `from nicegui import run` — prefer them over `asyncio.to_thread()` or a hand-rolled `run_in_executor`, because NiceGUI manages the pools and their shutdown
- `background_tasks.create()` for fire-and-forget coroutines — wraps `create_task` but keeps a reference (so the GC won't cancel it) and routes exceptions through NiceGUI's exception handler. Avoid bare `asyncio.create_task()` or `asyncio.ensure_future()` for this reason.
- Pass `context=` (a container element or `ui.context.client`, since 3.18) to run the task inside that context: elements it creates land in the container, and exceptions also reach the page's `ui.on_exception` handlers instead of only the global `app.on_exception` ones.
- Timers (`ui.timer()`) are safe: they schedule callbacks without blocking

### 8. Why `app.storage.user` and not a global dict

`app.storage.user` is per-user (session-scoped) and persistent across page reloads. A module-level `dict` is per-process (shared across all users) and lost on server restart. Always ask: "Should this be per-user, per-session, or global?" and pick accordingly:

| Storage                      | Scope                                                              | Persistence                           |
| ---------------------------- | ------------------------------------------------------------------ | ------------------------------------- |
| local variable in `@ui.page` | per page load                                                      | until page reload                     |
| `app.storage.client`         | per browser connection                                             | lost on page reload                   |
| `app.storage.tab`            | per browser tab                                                    | survives reload, lost when tab closes |
| `app.storage.user`           | per user (session cookie)                                          | until cookie expires                  |
| `app.storage.browser`        | per browser (signed cookie, read-only outside the initial request) | until cookie expires                  |
| `app.storage.general`        | all users                                                          | persistent on disk                    |
| module-level variable        | entire server                                                      | server restart                        |

### 9. The Outbox — why you don't need to batch updates manually

NiceGUI accumulates all element changes within a single event handler execution and sends them in one WebSocket message. You don't need to worry about "sending too many updates" within a single callback — they are automatically batched. However, updates from **different** async callbacks or timer ticks are sent separately.

### 10. Why `response_timeout` matters for `@ui.page`

The page builder function has a 3-second default timeout. If it takes longer, the client gets an error. Heavy work (DB queries, API calls, file loading) must be done via background tasks launched from within the page builder — the page delivers the skeleton UI immediately, then populates data asynchronously.

```python
@ui.page('/')
async def index():
    spinner = ui.spinner()
    label = ui.label()

    async def load():
        data = await slow_database_query()
        spinner.delete()
        label.set_text(data)

    background_tasks.create(load())
    # Page is delivered immediately; load() runs in background
```

---

## The Golden Rule – Python First

**Never reach for raw CSS, Quasar props, or JavaScript unless NiceGUI's Python API is insufficient.**

| Situation               | WRONG                                                      | RIGHT                                                 |
| ----------------------- | ---------------------------------------------------------- | ----------------------------------------------------- |
| Change background color | `ui.add_head_html('<style>body{background:blue}</style>')` | `ui.query('body').classes('bg-blue')`                 |
| Hide an element         | `element.run_method('hide')`                               | `element.visible = False`                             |
| Style a button          | `ui.button(...).style('background-color: green')`          | `ui.button(..., color='green')`                       |
| Center content          | raw flexbox CSS                                            | `with ui.row().classes('justify-center'):`            |
| React to input          | JS event listener                                          | `ui.input(on_change=handler)`                         |
| Repeat an action        | `asyncio.create_task(loop())`                              | `ui.timer(interval, callback)`                        |
| Navigate                | `ui.run_javascript('window.location = ...')`               | `ui.navigate.to(url)`                                 |
| Show a message          | custom HTML overlay                                        | `ui.notify('message')`                                |
| Copy to clipboard       | `ui.run_javascript("navigator.clipboard.writeText(...)")`  | `await ui.clipboard.write(text)`                      |
| Styled download link    | `ui.html('<a href=... style=...>')`                        | `ui.button('Download').props('href=/download tag=a')` |
| Blocking I/O call       | `requests.get(url)` in an async handler                    | `await run.io_bound(requests.get, url)`               |
| CPU-heavy work          | `asyncio.get_event_loop().run_in_executor(None, fn)`       | `await run.cpu_bound(fn)`                             |

---

## Styling API

Every element exposes three orthogonal styling methods that return `Self` (chainable):

### `.classes(add, *, remove, toggle, replace)`

Apply **Tailwind CSS** or **Quasar utility classes**. This is the primary styling tool.

```python
ui.label('Hello').classes('text-xl font-bold text-red-500')
ui.card().classes('shadow-lg p-4 bg-grey-2')
# remove a class
element.classes(remove='bg-red-500')
# toggle
element.classes(toggle='hidden')
```

### `.style(add, *, remove, replace)`

Inline CSS as a **semicolon-separated string**. Use only when no Tailwind/Quasar class fits.

```python
ui.label('Hi').style('font-size: 2rem; color: #333')
```

### `.props(add, *, remove)`

**Quasar component props** as space-separated `key` or `key=value` pairs.
Boolean props are `True` if no value is given.

```python
ui.button('Send').props('unelevated rounded color=positive')
ui.input('Name').props('outlined dense clearable')
ui.table(...).props('flat bordered')
```

### `ui.query(selector)`

Style arbitrary DOM elements (e.g. the page body):

```python
ui.query('body').classes('bg-grey-1')
ui.query('.nicegui-content').style('max-width: 960px; margin: auto')
```

### Color values

The `color` parameter (on button, badge, chip, etc.) accepts, in priority order:

1. Quasar color names (`primary`, `secondary`, `positive`, `negative`, `warning`, `info`, `dark`, `grey-5`, …)
2. Tailwind color names (`red-500`, `blue-200`, …)
3. CSS color values (`#ff0000`, `rgb(255,0,0)`, `red`)

### Custom colors

For brand or domain colors, register named colors with `ui.colors` (per page) or `app.colors` (app-wide) instead of repeating hex values in inline styles.
A registered name then works like a Quasar color name: in the `color` parameter, in the `color` and `text-color` props, and in the `text-<name>` and `bg-<name>` classes.
These classes are `!important`, so no `!important` inline styles are needed to override Quasar.

```python
app.colors(brand='#187C61', warn_soft='#FDE68A')  # underscores become dashes: warn-soft
ui.button('Save', color='brand')
ui.button('Details').props('flat text-color=brand')
ui.label('Hint').classes('bg-warn-soft')
```

---

## Layout Elements (Context Managers)

All layout elements are used as context managers. Children are automatically placed inside them.

```python
with ui.row():               # horizontal flex row (wrapping by default)
    ui.button('A')
    ui.button('B')

with ui.column():            # vertical flex column
    ui.label('Top')
    ui.label('Bottom')

with ui.card():              # Quasar QCard with shadow
    with ui.card_section():
        ui.label('Title')

with ui.grid(columns=3):    # CSS grid
    for i in range(9):
        ui.label(str(i))

with ui.row().classes('w-full justify-between items-center'):
    ui.label('Left')
    ui.label('Right')

with ui.expansion('Details', icon='info'):
    ui.label('Hidden content')

with ui.scroll_area().classes('h-64'):
    for i in range(50):
        ui.label(f'Row {i}')

with ui.splitter() as splitter:
    with splitter.before:
        ui.label('Left pane')
    with splitter.after:
        ui.label('Right pane')
```

### Page structure elements

```python
with ui.header():
    ui.label('My App')

with ui.left_drawer():
    ui.label('Sidebar')

with ui.footer():
    ui.label('Footer')

ui.page_sticky('bottom-right', x_offset=20, y_offset=20)  # floating content

main = ui.column()                                   # a stable container to jump to
ui.skip_link('Skip to main content', target=main)    # keyboard-only link (WCAG 2.4.1); hidden until Tab focus,
                                                     # auto-moved to the top of the layout. target must be stable, not refreshable content.
```

---

## Input Elements

```python
ui.input('Name', value='Alice', on_change=handler)  # a cleared input holds '' (since 4.0), so test `not value`; ui.number and ui.select keep None
ui.input('Password', password=True, password_toggle_button=True)
ui.textarea('Notes', rows=5)
ui.number('Age', min=0, max=120, step=1)
ui.number('Price', format='%.2f', precision=2)  # format only changes the display (since 4.2); precision rounds the value
ui.select(['a', 'b', 'c'], value='a', on_change=handler)
ui.select({'Option A': 1, 'Option B': 2}, value=1)  # dict: label→value
ui.checkbox('Agree', value=False, on_change=handler)
ui.switch('Dark mode', value=False)
ui.radio(['Yes', 'No', 'Maybe'], value='Yes')
ui.toggle(['Left', 'Center', 'Right'], value='Left')
ui.slider(min=0, max=100, step=1, value=50)
ui.range(min=0, max=100, value={'min': 20, 'max': 80})
ui.knob(value=0.5, min=0, max=1, step=0.01)
ui.rating(max=5, value=3)
ui.color_input('Color', value='#ff0000')
ui.date(value='2024-01-01')              # returns ISO string
ui.time(value='12:00')
ui.date_input('Birthday')               # combined date picker + text input
ui.time_input('Time')
ui.upload(on_upload=handler, multiple=True,
          auto_upload=True, max_file_size=10_000_000, max_files=5, max_total_size=50_000_000)
ui.input_chips('Tags')                  # chip-based multi-value input
```

---

## Display Elements

````python
ui.label('Hello World')
ui.markdown('**Bold** and *italic*')
ui.markdown('```mermaid\ngraph TD; A-->B\n```',
            extras=['fenced-code-blocks', 'tables', 'mermaid'])  # `extras` REPLACES the default ['fenced-code-blocks', 'tables']
ui.markdown.default_extras = ['fenced-code-blocks', 'tables', 'mermaid']  # change the default for all ui.markdown (since 3.14)
ui.markdown('snake_case_name', extras={'tables': None, 'middle-word-em': False})  # mapping of name → option (since 4.2)
                                        # for extras that take options, e.g. 'link-patterns', 'header-ids', 'html-classes'
ui.code('print("hello")', language='python')
editor = ui.codemirror('def f():\n    return 42', language='Python')  # editable code editor
editor.line_anchors = {'a': 2}          # line anchors (since 3.16): stable {id: line} references that follow
                                        # their line through edits; read back for the current positions,
                                        # on_anchor_change= fires whenever a tracked position moves
editor.decorations = [                  # decorations (since 3.17): style, hide or annotate text without changing it
    {'kind': 'mark', 'from': 4, 'to': 5, 'class': 'bg-yellow-200'},        # style a character range
    {'kind': 'line', 'line': 2, 'class': 'bg-red-100'},                    # style a whole line (1-indexed)
    {'kind': 'replace', 'from': 13, 'to': 22, 'text': '…'},                 # hide a range, or show `text` instead (block=True folds lines)
    {'kind': 'widget', 'position': 0, 'text': '# hint', 'side': -1},       # insert text at a position (side: -1 before, 1 after)
]                                       # from/to/position are Python str indices into editor.value; `class` takes Tailwind
                                        # or your own CSS; in-place list edits sync too; reading back returns the specs as
                                        # declared (positions are not tracked like line anchors); decoration_html=True
                                        # renders `text` as sanitized HTML; `attributes` is applied raw — never pass untrusted input
editor.reveal_line(42)                  # scroll a 1-indexed line into view (since 3.18)
editor.on_focus_change(lambda e: ...)   # editor signals (since 3.18): e.focused
editor.on_viewport_change(lambda e: ...)  # e.from_line / e.to_line, first and last visible line (throttled to 100 ms)
editor.on_geometry_change(lambda e: ...)  # e.width / e.height / e.content_height (throttled to 100 ms)
                                        # all three also as constructor kwargs; a signal is only computed while a listener exists
editor.on_selection_change(lambda e: ...)  # since 4.1: e.ranges (one per cursor), e.main_index, e.main;
                                        # each range has anchor/head and from_/to/empty as str indices into editor.value,
                                        # so value[r.from_:r.to] is the selected text; throttled to 50 ms, also as constructor kwarg
ui.image('/path/to/image.png')          # or URL or base64; a string naming an existing local file is served as that file,
                                        # so validate untrusted input (also for ui.audio, ui.video, ui.download)
ui.audio('/path/to/audio.mp3')
ui.video('/path/to/video.mp4')
ui.icon('thumb_up', size='2rem', color='green')   # Material Design icons
ui.avatar('JD', color='blue')           # initials or image
ui.badge('3', color='red')
ui.chip('Tag', icon='label', color='primary')
ui.separator()
ui.space()                              # flexible spacer (flex: 1)
ui.spinner(size='lg', color='primary')
ui.skeleton(type='rect', height='2rem')
ui.circular_progress(value=0.4, min=0, max=1, size='xl', color='primary')
ui.linear_progress(value=0.4, show_value=True)
ui.link('Click here', target='https://example.com')
ui.link_target('section-1')             # in-page anchor, pair with ui.link(target='#section-1')
ui.html('<b>raw</b> HTML')             # use sparingly
ui.element('div').classes('grid grid-cols-3 gap-2')  # generic escape hatch for arbitrary tags
with ui.timeline():                                  # activity feed
    ui.timeline_entry('Did the thing', title='Step 1', subtitle='10:00')
ui.chat_message('Hello!', name='Alice', stamp='now', avatar='...')
ui.log(max_lines=100)                  # live-updating log display
````

---

## Data Display

```python
# Table (Quasar QTable)
columns = [
    {'name': 'name', 'label': 'Name', 'field': 'name', 'sortable': True},
    {'name': 'age', 'label': 'Age', 'field': 'age'},
]
rows = [{'name': 'Alice', 'age': 30}, {'name': 'Bob', 'age': 25}]
ui.table(columns=columns, rows=rows, row_key='name')  # pagination=10 for 10 rows per page; pagination_controls=False hides the bar (since 4.0)

# AG Grid (advanced grid)
grid = ui.aggrid({
    'columnDefs': [
        {'field': 'name'},
        {'field': 'age', ':valueFormatter': 'params => `${params.value} years`'},
    ],
    'rowData': rows,
    ':getRowId': 'params => params.data.name',  # stable row IDs; needed for run_row_method and row updates
})
# Options are sent as JSON, so a string stays a string. Prefix a key with ':' to have its value
# evaluated as a JavaScript expression (functions, regexes, objects) — without the colon, AG Grid
# gets a plain string where it expects a function, shows no rows and only logs a TypeError in the browser.
# AG Grid's own expression strings (e.g. 'x < 21' in cellClassRules) need no colon.
# Build from a pandas DataFrame (auto column defs):
# grid = ui.aggrid.from_pandas(df)

# Drive the client-side AG Grid API from Python (from inside an async handler):
async def select_all():
    await grid.run_grid_method('selectAll')
    await grid.run_row_method('Alice', 'setSelected', True)  # row ID from getRowId (or the row index as a string)

# Tree
ui.tree([
    {'id': 'root', 'label': 'Root', 'children': [
        {'id': 'child1', 'label': 'Child 1'},
    ]}
], label_key='label', node_key='id')

# JSON editor
ui.json_editor({'content': {'json': {'key': 'value'}}})
```

---

## Charts & Visualization

```python
# ECharts (versatile, good default for most chart types)
ui.echart({
    'xAxis': {'type': 'category', 'data': ['Mon', 'Tue', 'Wed']},
    'yAxis': {'type': 'value'},
    'series': [{'type': 'bar', 'data': [120, 200, 150]}],
})
# From a pyecharts Chart object:
# ui.echart.from_pyecharts(pyecharts_chart)

# Plotly
import plotly.graph_objects as go
fig = go.Figure(go.Bar(x=['A', 'B'], y=[1, 2]))
plot = ui.plotly(fig)
# Drive plotly.js directly instead of re-sending the whole figure (efficient for live/streaming data):
plot.run_plot_method('extendTraces', {'x': [[3]], 'y': [[5]]}, [0])  # append a point to trace 0

# Matplotlib / pyplot
with ui.pyplot(figsize=(6, 4)) as plot:
    import matplotlib.pyplot as plt
    plt.plot([1, 2, 3], [4, 5, 6])

# Live line plot (efficient for streaming data)
with ui.line_plot(n=50, update_every=5) as plot:
    plot.push(x_value, [y1, y2])

# uPlot (fast canvas charts for large or streaming time series; data = [x, y1, y2, ...])
plot = ui.uplot({'series': [{}, {'label': 'y', 'stroke': 'red'}]},
                [[0, 1, 2], [3, 1, 2]])  # keeps the user's x zoom on updates (keep_zoom=True)
plot.data = [[0, 1, 2, 3], [3, 1, 2, 4]]

# 3D Scene (Three.js)
with ui.scene() as scene:  # polar_grid=(radius, sectors, rings) for a circular floor (since 3.19)
    scene.sphere().move(x=1)
    scene.box().material('#ff0000')
    scene.cone().rotate(1.57, 0, 0, order='XYZ')  # order (since 3.19): lowercase (default 'xyz') = fixed world axes,
                                                  # uppercase = the object's own rotated axes, like THREE.Euler
scene.zoom_enabled = False  # also rotate_enabled / pan_enabled (since 4.2): toggle camera controls, bindable
# Objects: box, sphere, cylinder, ring, plane, cone, torus, capsule, lathe, extrusion, line, polyline, curve,
# quadratic_bezier_tube, point_cloud, text, text3d, texture, gltf, stl, group, spot_light, axes_helper
# (plane, cone, torus, capsule, lathe and polyline since 3.19; polyline supports per-vertex colors and dashed=True)
```

### Custom Three.js objects (since 3.16)

Subclass `Object3D` and pair it with a sibling JS module.
The `component=` path is resolved relative to the Python file — no manual registration needed.
`super().__init__(...)` args are forwarded positionally to the JS factory; `self.run_method('<name>', *args)` dispatches to a same-named method on the component instance.

```python
# pulsing_sphere.py
from nicegui.elements.scene import Object3D

class PulsingSphere(Object3D, component='pulsing_sphere.js'):
    def __init__(self, radius: float = 1.0) -> None:
        super().__init__(radius)
    def set_scale(self, s: float):
        self.run_method('set_scale', s)
```

```js
// pulsing_sphere.js — default-export a class
import { THREE } from "nicegui-scene";

export default class PulsingSphere {
  mesh;
  // or: create_geometry(...) for a plain BufferGeometry
  create_mesh(radius) {
    this.mesh = new THREE.Mesh(
      new THREE.SphereGeometry(radius, 32, 16),
      new THREE.MeshPhongMaterial({ transparent: true }),
    );
    return this.mesh;
  }
  set_scale(s) { this.mesh.scale.set(s, s, s); }
  // optional hooks: apply_material({ color, opacity, side }), created()
}
```

Use `create_geometry(...args)` to return only a `THREE.BufferGeometry` — the framework wraps it in a `MeshPhongMaterial` and the built-in `material()` / `scale()` / `move()` controls work automatically; passing `wireframe=True` to `super().__init__()` renders it as line segments instead.
Use `create_mesh(...args)` when you need to keep a handle on the mesh for your own methods.

In event handlers and timers, create custom objects inside `with scene:`, otherwise they raise a `RuntimeError` (since 4.0); the same goes for custom `Layer` subclasses and `with leaflet:`.
For the same reason, write `on_click=lambda: scene.box()` instead of `on_click=scene.box`.

Optional lifecycle hooks (the framework calls them only if defined): `apply_material({ color, opacity, side })` overrides the default material handling (useful for groups/GLTF with many sub-meshes), `created()` runs after the mesh is created by the scene.

---

## Navigation & Dialogs

```python
# Tabs
with ui.tabs() as tabs:
    ui.tab('home', label='Home', icon='home')
    ui.tab('settings', label='Settings', icon='settings')
with ui.tab_panels(tabs, value='home'):
    with ui.tab_panel('home'):
        ui.label('Home content')
    with ui.tab_panel('settings'):
        ui.label('Settings content')

# Dialog
with ui.dialog() as dialog:
    with ui.card():
        ui.label('Are you sure?')
        with ui.row():
            ui.button('Yes', on_click=dialog.close)
            ui.button('No', on_click=dialog.close)
ui.button('Open', on_click=dialog.open)
# dialog, menu and popup share open() / close() / toggle()

# Popup (since 3.15): placed *inside* the element that should open it;
# shown as a menu, or as a dialog below the "breakpoint" prop (default 450px)
with ui.label('Click me'):
    with ui.popup() as popup:
        ui.input('Name').props('autofocus').on('keydown.enter', popup.close)

# Menu
with ui.button('Menu'):
    with ui.menu():
        ui.menu_item('Option 1', on_click=handler)
        ui.menu_item('Option 2', on_click=handler)

# Context menu
with ui.label('Right-click me'):
    with ui.context_menu():
        ui.menu_item('Action', on_click=handler)

# Stepper
with ui.stepper() as stepper:
    with ui.step('Step 1'):
        ui.label('First step')
        with ui.stepper_navigation():
            ui.button('Next', on_click=stepper.next)
    with ui.step('Step 2'):
        ui.label('Second step')
        with ui.stepper_navigation():
            ui.button('Back', on_click=stepper.previous)
            ui.button('Finish')

# Carousel
with ui.carousel(animated=True) as carousel:
    with ui.carousel_slide():
        ui.label('Slide 1')
    with ui.carousel_slide():
        ui.label('Slide 2')

# Pagination
ui.pagination(min=1, max=10, direction_links=True)
```

---

## Binding System

Bind element properties to Python objects reactively. Changes propagate automatically — no manual `.update()` needed.

```python
class State:
    name = 'Alice'
    visible = True

state = State()

# Two-way binding (element ↔ object)
ui.input('Name').bind_value(state, 'name')

# One-way: object → element (read-only display)
ui.label().bind_text_from(state, 'name')

# One-way: element → object
ui.input().bind_value_to(state, 'name')

# Visibility binding
ui.label('Hello').bind_visibility_from(state, 'visible')

# With value transformation
ui.label().bind_text_from(state, 'name', backward=lambda v: f'Hello, {v}!')

# Bind to dict key
data = {'count': 0}
ui.label().bind_text_from(data, 'count', backward=str)

# Bind to nested key (tuple path, since v3.10)
ui.label().bind_text_from(state, ('nested', 'key'))
```

Available bind methods (all support `forward`/`backward` transform functions):

- `bind_value` / `bind_value_from` / `bind_value_to`
- `bind_text` / `bind_text_from` / `bind_text_to`
- `bind_visibility` / `bind_visibility_from` / `bind_visibility_to`
- `bind_content` / `bind_content_from` / `bind_content_to` (for `ui.html`, `ui.markdown`)
- `bind_source` / `bind_source_from` / `bind_source_to` (for `ui.image`, `ui.audio`, etc.)

---

## Refreshable UI

Use `@ui.refreshable` to rebuild a section of the UI on demand:

```python
items = ['Apple', 'Banana']

@ui.refreshable
def item_list():
    for item in items:
        ui.label(item)

item_list()  # initial render

def add_item():
    items.append('Cherry')
    item_list.refresh()  # clears and rebuilds

ui.button('Add', on_click=add_item)
```

Use `ui.state()` for local state within a refreshable (React-style):

```python
@ui.refreshable
def counter():
    count, set_count = ui.state(0)
    ui.label(f'Count: {count}')
    ui.button('+1', on_click=lambda: set_count(count + 1))
```

Use `@ui.refreshable_method` for methods in classes:

```python
class MyView:
    def __init__(self):
        self.data = []

    @ui.refreshable_method
    def render(self):
        for item in self.data:
            ui.label(item)
```

---

## Timer

```python
# Repeating timer
ui.timer(1.0, lambda: label.set_text(str(datetime.now())))

# Run once after delay
ui.timer(5.0, callback, once=True)

# Timer with activation control
t = ui.timer(0.1, callback, active=False)
t.activate()
t.deactivate()
t.cancel()

# Async callback
async def update():
    data = await fetch_data()
    label.set_text(data)

ui.timer(5.0, update)
```

---

## Pages & Routing

```python
# Per-user private page (each visitor gets their own instance)
@ui.page('/dashboard')
def dashboard():
    ui.label('Welcome!')

# With path parameter (FastAPI style)
@ui.page('/item/{item_id}')
def item_page(item_id: int):
    ui.label(f'Item {item_id}')

# Slow page builder? Raise the per-page timeout (default 3s; see Mental Model #10).
@ui.page('/heavy', response_timeout=15)
async def heavy():
    data = await slow_query()
    ui.label(str(data))

# Script mode: ui.* calls at the top level of the entry script (no @ui.page)
# → NiceGUI re-executes the script once per client connection.
# Each visitor gets a fresh execution and their own UI instance.
# State in *imported* modules is still process-wide (shared across users).

# Navigation
ui.navigate.to('/dashboard')
ui.navigate.to('https://example.com', new_tab=True)
ui.navigate.back()
ui.navigate.forward()
ui.navigate.reload()

# Page title
ui.page_title('My App')
```

---

## Storage

Requires `ui.run(storage_secret='...')` for `user` and `browser`.

```python
from nicegui import app

# Per-user persistent storage (survives page reload, browser-session scoped)
app.storage.user['username'] = 'Alice'
name = app.storage.user.get('username', 'Guest')

# Global shared storage (all users, persistent)
app.storage.general['visit_count'] = app.storage.general.get('visit_count', 0) + 1

# Per-connection in-memory (lost on page reload)
app.storage.client['temp'] = 'value'

# Per-browser-tab in-memory
app.storage.tab['step'] = 2

# Read-only browser session data
session_id = app.storage.browser.get('id')
```

---

## Events

```python
# Constructor callbacks (most common)
ui.button('Click', on_click=handler)
ui.input('Name', on_change=handler, on_focus=handler, on_blur=handler)
ui.upload(on_upload=handler, on_rejected=handler)
ui.keyboard(on_key=handler)

# .on() for any DOM/Vue event
ui.label('Hover me').on('mouseover', handler)
ui.image(...).on('click', handler, ['offsetX', 'offsetY'])  # pass specific args

# Throttle high-frequency events
ui.input().on('keydown', handler, throttle=0.1)

# Client-side only (no server round-trip)
ui.button().on('click', js_handler='() => alert("hello")')

# await a one-time event
btn = ui.button('Click me')
await btn.clicked()
```

Event argument objects have `.sender` (the element) and `.client` attributes.
Input/value events have `.value` and `.previous_value`.

---

## Notifications & Feedback

```python
ui.notify('Saved!', type='positive')
ui.notify('Error!', type='negative', position='top')
ui.notify('Warning', type='warning', close_button='Dismiss')
ui.notify('Loading…', type='ongoing')
ui.notify('Saved!', group='save')   # `group` is forwarded to Quasar's Notify via **kwargs; identical groups merge with a counter

# Persistent notification object
n = ui.notification('Processing…', spinner=True)
# later:
n.message = 'Done!'
n.spinner = False
n.type = 'positive'
n.dismiss()
```

---

## JavaScript Interop

Only use when no Python API exists:

```python
# Run JS and ignore result (fire-and-forget)
ui.run_javascript('document.title = "New Title"')

# Run JS and await result
result = await ui.run_javascript('return window.innerWidth')

# Address a specific element; its DOM ID is element.html_id (`ng-12` since 4.0, formerly `c12`)
ui.run_javascript(f'getHtmlElement({label.id}).innerText += " Hello!"')

# Call a method on a specific element's Vue component
await element.run_method('methodName', arg1, arg2)

# Get a computed Vue prop
value = await element.get_computed_prop('propName')

# Add global CSS
ui.add_css('body { font-family: monospace; }')

# Add raw HTML to <head> or <body> (last resort)
ui.add_head_html('<link rel="preconnect" href="...">')
ui.add_body_html('<script src="..."></script>')
```

### Custom JSON serialization (since 3.19)

Everything sent to the browser (element props, event arguments, `ui.run_javascript` arguments) and `app.storage` is serialized as JSON.
Basic types, dataclasses, enums, dates and NumPy arrays work out of the box.
For other types, register a converter instead of converting by hand at every call site:

```python
from pydantic import BaseModel
from nicegui import json

class Person(BaseModel):
    name: str

json.register_type(BaseModel, BaseModel.model_dump)  # also covers subclasses; first matching registration wins
ui.aggrid({'columnDefs': [{'field': 'name'}], 'rowData': [Person(name='Alice')]})
```

Natively supported types (dataclasses, datetimes, …) cannot be overridden, and the conversion is one-way: `app.storage` returns the converted JSON structure, not the original object.

---

## Global App & Lifecycle

```python
from nicegui import app, ui

# Startup / shutdown hooks
app.on_startup(async_function)
app.on_shutdown(async_function)
app.on_connect(handler)         # new client connects
app.on_disconnect(handler)      # client disconnects
app.on_exception(handler)       # unhandled exceptions (any context); per-page counterpart: ui.on_exception
app.on_page_exception(handler)  # unhandled exceptions raised inside a @ui.page builder
app.on_delete(handler)          # @ui.page client instance is being deleted (per-page teardown)

# Custom FastAPI routes alongside NiceGUI
@app.get('/api/data')
async def get_data():
    return {'value': 42}

# Serve static / media files via NiceGUI's first-class helpers
# (prefer these over app.mount(StaticFiles(...)) — they respect the URL prefix and per-request headers)
app.add_static_files('/static', 'path/to/static_dir')   # whole directory
app.add_static_file(local_file='path/to/file.png', url_path='/icon.png')
app.add_media_files('/media', 'path/to/videos')         # streamable (Range-request support)
app.add_media_file(local_file='path/to/clip.mp4', url_path='/clip.mp4')

# Middleware (FastAPI passthrough) — standard pattern for auth, CORS, request logging
from starlette.middleware.base import BaseHTTPMiddleware
app.add_middleware(BaseHTTPMiddleware, dispatch=auth_dispatch)

# Run — most relevant flags (the values shown are examples; the default follows in the comment)
ui.run(
    host='0.0.0.0',                  # default: '0.0.0.0', or '127.0.0.1' in native mode
    port=8080,                       # default: 8080, or an open port in native mode; set it here —
                                     # NICEGUI_HOST/NICEGUI_PORT env vars are internal, ignored and warned about (since 3.17)
    title='My App',                  # default: 'NiceGUI'; can be overwritten per page
    favicon='🚀',                    # default: None (NiceGUI icon); emoji, local image path, http(s) URL, data URL or inline SVG
    dark=None,                       # default: False; None = follow system
    language='en-US',                # default: None (Quasar element language)
    storage_secret='my-secret',      # default: None; required for app.storage.user and app.storage.browser
    root=None,                       # default: None; root page function (since 3.0)
    viewport='width=device-width, initial-scale=1',   # this is also the default
    reload=True,                     # default: True; auto-reload on file change (dev only)
    show=False,                      # default: True, i.e. the browser is opened automatically
    reconnect_timeout=3.0,           # default: 3.0; grace period for a client to reconnect
    binding_refresh_interval=0.1,    # default: 0.1; bindings pull-loop interval, raise to reduce CPU
    tailwind=True,                   # default: True; disable to drop the Tailwind runtime
    unocss=None,                     # default: None; 'mini'/'wind3'/'wind4' uses UnoCSS instead of Tailwind (since 3.7)
    prod_js=True,                    # default: True; production-minified Vue/Quasar bundles
    fastapi_docs=False,              # default: False; True exposes /docs, /redoc, /openapi.json
    endpoint_documentation='none',   # default: 'none'; which routes those docs list ('internal'/'page'/'all')
    markdown=False,                  # default: False; experimental: serve your own pages as Markdown to agents
                                     # (Accept: text/markdown, or recognized agent UAs); override per page via @ui.page(markdown=...)
    # Native desktop window (pywebview) — flagship offline mode:
    native=False,                    # default: False; True opens a native window instead of a browser
    window_size=(1024, 768),         # default: None; implies native=True
    fullscreen=False,                # default: False; implies native=True
    frameless=False,                 # default: False; implies native=True
    # Tech preview: temporary public URL without port-forwarding
    on_air=None,                     # default: None; True for an anonymous tunnel, or a device token string
)

# Mount NiceGUI inside an existing FastAPI app instead of using ui.run()
# (e.g. when NiceGUI is one piece of a larger API service)
from fastapi import FastAPI
fastapi_app = FastAPI()

@ui.page('/admin')
def admin():
    ui.label('Admin UI')

ui.run_with(fastapi_app, mount_path='/gui', storage_secret='…')
# `uvicorn module:fastapi_app` — NiceGUI is mounted at /gui, FastAPI routes coexist.
```

---

## Background Tasks (Async)

```python
from nicegui import background_tasks

# NEVER use asyncio.create_task() — the GC may cancel it
# ALWAYS use background_tasks.create()
background_tasks.create(my_coroutine(), name='my-task')

# Run the task inside a page context (since 3.18): elements it creates go into `container`,
# and exceptions reach the page's ui.on_exception handlers (not only the global app.on_exception)
background_tasks.create(my_coroutine(), context=container)   # or context=ui.context.client

# Inside a @ui.page handler, run something after the page is built
async def long_work():
    await asyncio.sleep(5)
    label.set_text('Done')

@ui.page('/')
async def index():
    label = ui.label('Working…')
    background_tasks.create(long_work())
```

---

## Blocking Code (`run.io_bound` / `run.cpu_bound`)

Anything that blocks freezes the whole app (see Mental Model #7). NiceGUI ships two wrappers so you don't have to manage executors yourself:

```python
from nicegui import run

# Blocking I/O (requests, file access, DB drivers without async support) → thread pool
response = await run.io_bound(requests.get, url, timeout=3)

# CPU-heavy work → process pool (arguments and return value must be picklable,
# so pass module-level functions, not lambdas or closures)
result = await run.cpu_bound(compute, data)

# Optional: choose the multiprocessing start method for the cpu_bound pool (since 3.15).
# Set it before ui.run(); the default is 'spawn' (since 4.0), None keeps the platform default.
run.process_pool_start_method = 'fork'
```

Both must be awaited from an async context and raise `asyncio.CancelledError` when the call is cancelled or the app has shut down (since 4.0; before they returned `None`). They still work in `app.on_shutdown` handlers.

With "spawn", every worker re-imports the main module and with it NiceGUI (~80 MB per worker).
To avoid that, guard the NiceGUI part by the process name (since 4.2); `if __name__ == '__main__':` is not enough, as it also skips the server process with `reload=True`:

```python
import multiprocessing

def compute(n: int) -> int:  # outside the guard, so the workers can unpickle it
    return sum(i * i for i in range(n))

if not multiprocessing.current_process().name.startswith('NiceGUIWorker'):
    from nicegui import run, ui
    ...
    ui.run()
```

---

## Element Reference

### Text & Media

| Element                                    | Description                                          |
| ------------------------------------------ | ---------------------------------------------------- |
| `ui.label(text)`                           | Plain text                                           |
| `ui.markdown(content)`                     | Markdown with auto-dedent                            |
| `ui.html(content)`                         | Raw HTML                                             |
| `ui.code(content, language)`               | Syntax-highlighted code block                        |
| `ui.codemirror(value, language)`           | Editable code editor                                 |
| `ui.mermaid(content)`                      | Mermaid diagram                                      |
| `ui.restructured_text(content)`            | RST content                                          |
| `ui.image(source)`                         | Image (path, URL, or base64)                         |
| `ui.interactive_image(source)`             | Image with click/hover events                        |
| `ui.audio(source)`                         | Audio player                                         |
| `ui.video(source)`                         | Video player                                         |
| `ui.icon(name)`                            | Material Design icon                                 |
| `ui.avatar(text_or_icon)`                  | Avatar (initials or icon)                            |
| `ui.badge(text)`                           | Small badge label                                    |
| `ui.chip(text)`                            | Chip / tag                                           |
| `ui.link(text, target)`                    | Hyperlink                                            |
| `ui.chat_message(text, name)`              | Chat bubble                                          |
| `ui.log(max_lines)`                        | Auto-scrolling log                                   |
| `ui.link_target(name)`                     | In-page anchor (pair with `ui.link(target='#name')`) |
| `ui.timeline()` / `ui.timeline_entry(...)` | Activity feed / timeline                             |
| `ui.circular_progress(value)`              | Circular progress indicator                          |
| `ui.linear_progress(value)`                | Linear progress bar                                  |

### Input

| Element                 | Description                                    |
| ----------------------- | ---------------------------------------------- |
| `ui.input(label)`       | Text input                                     |
| `ui.textarea(label)`    | Multi-line text                                |
| `ui.number(label)`      | Numeric input                                  |
| `ui.select(options)`    | Dropdown select                                |
| `ui.radio(options)`     | Radio group                                    |
| `ui.toggle(options)`    | Toggle button group                            |
| `ui.checkbox(text)`     | Checkbox                                       |
| `ui.switch(text)`       | Toggle switch                                  |
| `ui.slider(min, max)`   | Range slider                                   |
| `ui.range(min, max)`    | Dual-handle range                              |
| `ui.knob(value)`        | Rotary knob                                    |
| `ui.rating(max)`        | Star rating                                    |
| `ui.color_input(label)` | Color picker input                             |
| `ui.color_picker()`     | Popover color picker (attach to a button/icon) |
| `ui.date(value)`        | Date picker                                    |
| `ui.time(value)`        | Time picker                                    |
| `ui.date_input(label)`  | Date input with picker                         |
| `ui.time_input(label)`  | Time input with picker                         |
| `ui.upload()`           | File upload                                    |
| `ui.input_chips(label)` | Multi-value chip input                         |
| `ui.editor(value)`      | WYSIWYG rich text editor                       |

### Layout & Structure

| Element                                                             | Description                                                                  |
| ------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| `ui.row()`                                                          | Horizontal flex row                                                          |
| `ui.column()`                                                       | Vertical flex column                                                         |
| `ui.grid(columns)`                                                  | CSS grid                                                                     |
| `ui.card()`                                                         | Card container                                                               |
| `ui.card_section()`                                                 | Card section                                                                 |
| `ui.card_actions()`                                                 | Card action bar                                                              |
| `ui.expansion(label)`                                               | Collapsible section                                                          |
| `ui.scroll_area()`                                                  | Scrollable container                                                         |
| `ui.splitter()`                                                     | Resizable split panes                                                        |
| `ui.separator()`                                                    | Horizontal divider                                                           |
| `ui.space()`                                                        | Flexible spacer                                                              |
| `ui.header()`                                                       | Page header                                                                  |
| `ui.footer()`                                                       | Page footer                                                                  |
| `ui.left_drawer()`                                                  | Left sidebar drawer                                                          |
| `ui.right_drawer()`                                                 | Right sidebar drawer                                                         |
| `ui.drawer(side)`                                                   | Sidebar drawer with `side='left'` / `'right'` (base of the two above)        |
| `ui.page_sticky(position)`                                          | Fixed-position overlay                                                       |
| `ui.page_scroller()`                                                | Scroll-to-top button                                                         |
| `ui.teleport(to)`                                                   | Render child in different DOM location                                       |
| `ui.list()` + `ui.item()` + `ui.item_section()` + `ui.item_label()` | Quasar QList / QItem                                                         |
| `ui.button_group()`                                                 | Group of related buttons (Quasar QBtnGroup)                                  |
| `ui.dropdown_button(text)`                                          | Split/dropdown button with menu                                              |
| `ui.slide_item(text)`                                               | Swipeable list item (mobile pattern)                                         |
| `ui.element(tag)`                                                   | Generic escape hatch for arbitrary HTML tags                                 |
| `ui.keep_alive()`                                                   | Vue `<keep-alive>` wrapper — preserves child state across visibility changes |
| `ui.skip_link(text, target=el)`                                     | Keyboard "skip to content" accessibility link (WCAG 2.4.1)                   |

### Navigation

| Element                         | Description             |
| ------------------------------- | ----------------------- |
| `ui.tabs()` + `ui.tab_panels()` | Tab navigation          |
| `ui.stepper()`                  | Step-by-step wizard     |
| `ui.carousel()`                 | Image/slide carousel    |
| `ui.pagination(min, max)`       | Page number controls    |
| `ui.sub_pages()`                | Nested sub-page routing |

### Overlay & Feedback

| Element                | Description             |
| ---------------------- | ----------------------- |
| `ui.dialog()`          | Modal dialog            |
| `ui.menu()`            | Dropdown menu           |
| `ui.popup()`           | Popup inside its anchor |
| `ui.context_menu()`    | Right-click menu        |
| `ui.tooltip(text)`     | Hover tooltip           |
| `ui.notification(msg)` | Persistent notification |
| `ui.spinner()`         | Loading spinner         |
| `ui.skeleton()`        | Placeholder skeleton    |
| `ui.fab(icon)`         | Floating action button  |
| `ui.fab_action(icon)`  | FAB sub-action          |

### Data & Charts

| Element                           | Description                    |
| --------------------------------- | ------------------------------ |
| `ui.table(columns, rows)`         | Quasar data table              |
| `ui.aggrid(options)`              | AG Grid                        |
| `ui.tree(nodes)`                  | Foldable tree                  |
| `ui.json_editor(content)`         | JSON editor                    |
| `ui.echart(options)`              | Apache ECharts                 |
| `ui.plotly(figure)`               | Plotly chart                   |
| `ui.matplotlib()` / `ui.pyplot()` | Matplotlib figure              |
| `ui.altair(chart)`                | Vega-Altair chart              |
| `ui.highchart(options)`           | Highcharts (requires license)  |
| `ui.line_plot(n)`                 | Efficient streaming line chart |
| `ui.uplot(options, data)`         | uPlot (fast canvas charts)     |

### Advanced / Specialized

| Element                   | Description                                    |
| ------------------------- | ---------------------------------------------- |
| `ui.scene()`              | Interactive 3D (Three.js)                      |
| `ui.scene_view(scene)`    | Second camera onto an existing `ui.scene`      |
| `ui.leaflet()`            | Interactive map (Leaflet.js)                   |
| `ui.interactive_image()`  | Image with SVG overlays                        |
| `ui.joystick()`           | Virtual joystick                               |
| `ui.keyboard(on_key)`     | Global keyboard listener                       |
| `ui.xterm()`              | Terminal emulator                              |
| `ui.anywidget(widget)`    | Embed anywidget                                |
| `ui.timer(interval, cb)`  | Repeating/one-shot timer                       |
| `ui.fullscreen()`         | Programmatic fullscreen control (since 2.11.0) |
| `ui.parallax(source)`     | Parallax-image header (Quasar QParallax)       |
| `ui.dark_mode()`          | Dark mode toggle                               |
| `ui.colors(primary, ...)` | Theme colors and custom named colors           |
| `ui.query(selector)`      | Style arbitrary DOM elements                   |

### Global Functions

| Function                                | Description                                               |
| --------------------------------------- | --------------------------------------------------------- |
| `ui.notify(msg)`                        | Toast notification                                        |
| `ui.navigate.to(url)`                   | Navigate to URL                                           |
| `ui.navigate.back/forward/reload()`     | Browser history navigation                                |
| `ui.run_javascript(code)`               | Execute JS (await for result)                             |
| `ui.download(src)`                      | Trigger file download                                     |
| `ui.clipboard.write(text)`              | Write to clipboard                                        |
| `ui.clipboard.read()`                   | Read from clipboard (await)                               |
| `ui.update(element)`                    | Force push element update                                 |
| `ui.refreshable`                        | Decorator for rebuilding UI sections                      |
| `ui.refreshable_method`                 | Same, for class methods                                   |
| `ui.state(value)`                       | Local state inside `@ui.refreshable`                      |
| `ui.page_title(title)`                  | Set browser tab title                                     |
| `ui.add_css(code)`                      | Global styles                                             |
| `ui.add_head_html(html)`                | Inject into `<head>`                                      |
| `ui.add_body_html(html)`                | Inject into `<body>`                                      |
| `ui.on(event, handler)`                 | Global app event listener                                 |
| `ui.on_exception(handler)`              | Per-page exception handler (`app.on_exception` is global) |
| `ui.status_code(code)`                  | Set HTTP response status                                  |
| `ui.context.client` / `ui.context.slot` | Access current client / slot from utility code            |
| `ui.run_with(fastapi_app, ...)`         | Mount NiceGUI inside an existing FastAPI app              |

---

## Named Slots

Most elements have only a `default` slot. Complex elements (table, drawer, etc.) have named slots
for injecting custom content into specific areas:

```python
# Table header slot
table = ui.table(columns=columns, rows=rows)
with table.add_slot('header'):
    with table.add_slot('header-cell-name'):
        ui.label('NAME').classes('font-bold')

# Drawer toggle slot
with ui.header():
    with ui.button(icon='menu').props('flat'):
        pass  # default
    ui.label('My App')

# Dialog default slot is just 'with dialog:'
with ui.dialog() as dialog:
    ui.label('Content goes in default slot')
```

---

## Element Markers (Testing & Querying)

Use `.mark()` to tag elements for testing and `ElementFilter`:

```python
# Mark elements
ui.button('Submit').mark('submit-btn')
ui.input('Email').mark('email-input')
ui.label().mark('result-label')

# In tests (User fixture):
async def test_form(user: User):
    await user.open('/')
    await user.type('test@example.com', marker='email-input')
    await user.click('submit-btn')
    await user.should_see(marker='result-label')

# ElementFilter in app code (for reducing global vars):
from nicegui.element_filter import ElementFilter
labels = ElementFilter(marker='result-label')
for label in labels:
    label.set_text('Updated')
```

---

## Common Patterns

### Dynamic list

```python
names = ['Alice', 'Bob']

@ui.refreshable
def name_list():
    for name in names:
        with ui.row().classes('items-center'):
            ui.label(name)
            ui.button(icon='delete', on_click=lambda n=name: remove(n)).props('flat dense')

def remove(name):
    names.remove(name)
    name_list.refresh()

name_list()
ui.button('Add', on_click=lambda: (names.append('New'), name_list.refresh()))
```

### Reactive form with validation

```python
ui.input('Email', validation={'Must contain @': lambda v: '@' in v})
ui.number('Age', min=0, max=150, validation={'Too young': lambda v: v >= 18})
ui.input('Name', validation={'Name taken': is_available})  # async checks in the dict are awaited (since 4.1)
```

### Async data loading

```python
@ui.page('/')
async def index():
    spinner = ui.spinner()
    async def load():
        data = await fetch_data()
        spinner.delete()
        ui.label(str(data))
    background_tasks.create(load())
```

### Card grid layout

```python
with ui.grid(columns=3).classes('w-full gap-4'):
    for item in items:
        with ui.card().classes('cursor-pointer hover:shadow-lg') \
                .on('click', lambda i=item: select(i)):
            ui.image(item.image).classes('w-full')
            ui.label(item.title).classes('font-bold')
            ui.label(item.description).classes('text-sm text-grey')
```

### Bind label to slider value

```python
slider = ui.slider(min=0, max=100, value=50)
ui.label().bind_text_from(slider, 'value', backward=lambda v: f'Value: {v}')
```

---

## Anti-Patterns to Avoid

```python
# BAD: raw JS for styling
ui.run_javascript("document.querySelector('.my-class').style.color = 'red'")
# GOOD:
ui.query('.my-class').style('color: red')

# BAD: asyncio.create_task() or asyncio.ensure_future() — bare task references
#      may be GC-cancelled, and exceptions are silently swallowed unless awaited
asyncio.create_task(my_coro())
asyncio.ensure_future(my_coro())
# GOOD: keeps a reference + routes exceptions through NiceGUI's exception handler
background_tasks.create(my_coro())

# BAD: run_javascript for clipboard
await ui.run_javascript("navigator.clipboard.writeText('https://example.com')")
# GOOD:
await ui.clipboard.write('https://example.com')

# BAD: raw HTML for a styled download link
ui.html('<a href="/download" style="color: white; background: green; padding: 8px">Download</a>')
# GOOD: ui.button with tag=a renders as an <a> element with full Quasar styling
ui.button('Download', icon='download') \
    .props('href=/download tag=a unelevated color=primary')

# BAD: blocking I/O in async handler
async def on_click():
    data = requests.get(url).json()  # blocks the event loop!
# GOOD: an async client, …
async def on_click():
    async with httpx2.AsyncClient() as client:
        data = (await client.get(url)).json()
# … or the blocking call wrapped in a thread
async def on_click():
    data = (await run.io_bound(requests.get, url)).json()

# BAD: rebuilding entire page on every change
@ui.page('/')
def index():
    ...  # all dynamic content here, triggers full reload
# GOOD: use @ui.refreshable for the dynamic sections only

# BAD: inline style for something Tailwind/Quasar already provides
ui.label('Big').style('font-size: 1.5rem; font-weight: bold')
# GOOD:
ui.label('Big').classes('text-2xl font-bold')

# BAD: add_head_html for page background
ui.add_head_html('<style>body { background: #f0f0f0 }</style>')
# GOOD:
ui.query('body').classes('bg-grey-2')

# BAD: passing Quasar-specific values to .style()
ui.button().style('background-color: var(--q-primary)')
# GOOD: let NiceGUI handle Quasar theme
ui.button(color='primary')

# BAD: configuring host/port via NICEGUI_* environment variables — they are internal to NiceGUI,
#      ui.run() overwrites them and (since 3.17) logs a warning; the app serves on port= (default 8080)
os.environ['NICEGUI_PORT'] = '8113'   # or: NICEGUI_PORT=8113 python main.py
# GOOD: read your own variable and pass it explicitly
ui.run(port=int(os.environ.get('PORT', 8080)))
```

---

## Testing

Prefer the `User` fixture (no browser, fast, same async context):

```python
async def test_counter(user: User) -> None:
    await user.open('/')
    await user.click('Increment')
    await user.should_see('Count: 1')
```

`user.should_see(...)`, `user.should_not_see(...)` and `user.find(...)` always search the whole page (including header, drawers and footer).
They match what the user would read: text, labels, placeholders, option labels, and (since 3.18) the values that input fields display — `ui.number(value=42)` is found by `'42'`, `ui.input`, `ui.textarea`, `ui.date_input` etc. by their value, `ui.input_chips` by each chip.
Values that are not shown as text (sliders, checkboxes, hidden progress values) are deliberately not matched.
When markers or content repeat across the page, limit them to one subtree with `user.scope(...)` (since 3.16):

```python
with user.scope(marker='left-card'):  # same filter args as user.find(), must match exactly one element
    await user.should_see('Apple')
    user.find('Buy').click()
```

The fixtures load the app's main file (`main_file` option, default `main.py`) before each test.
To load none, leave it empty (`main_file = ""` under `[tool.pytest.ini_options]`) and register the pages each test needs, e.g. with `@ui.page` inside the test function.

Use the `Screen` fixture only when JavaScript or real browser rendering is required:

```python
def test_chart(screen: Screen) -> None:
    screen.open('/')
    screen.should_contain('canvas')  # chart rendered
    screen.should_not_contain('Loading')  # waits for the text to disappear (since 4.0); duration=0.5 also checks that it stays away
```

---

## Project Structure (Recommended)

```
my_app/
├── main.py           # ui.run() entry point, top-level shared UI
├── pages/
│   ├── dashboard.py  # @ui.page('/dashboard') def dashboard(): ...
│   └── settings.py
├── components/       # Reusable @ui.refreshable functions or classes
│   └── navbar.py
└── models/           # Plain Python data classes / state objects
    └── state.py
```

**Key rules for project structure:**

- Keep files under 200–300 lines where practical; refactor when a file grows unwieldy (applies to app code, not to NiceGUI library internals)
- `@ui.page` functions are free functions or static methods (not instance methods)
- Put high-level/interesting code at the top of files; helper functions below their usage
- Shared UI that every page uses (header, nav) lives at module level or in a shared `@ui.refreshable`

---

## Multi-Page App Pattern

```python
# main.py
from nicegui import app, ui
from pages import dashboard, settings  # imports trigger @ui.page registration

@ui.page('/')
def index():
    ui.navigate.to('/dashboard')

ui.run(storage_secret='my-secret', title='My App')
```

```python
# pages/dashboard.py
from nicegui import ui

@ui.page('/dashboard')
def dashboard():
    with ui.header():
        ui.label('Dashboard').classes('text-xl font-bold')
    with ui.column().classes('p-4'):
        ui.label('Welcome!')
```

---

## Coding Standards

These follow NiceGUI project conventions and work well for NiceGUI-based apps:

### Python Style

- **Single quotes** for strings: `'hello'` not `"hello"` (in Python code)
- **f-strings** preferred over `.format()` or `%`
- **`# NOTE:`** only to draw special attention (e.g. changes that need to be mirrored elsewhere); plain comments otherwise
- **No mutable defaults**: use `None` instead of `[]` or `{}`
- **`contextlib.suppress()`** instead of `try: ... except: pass`
- **`background_tasks.create()`** instead of `asyncio.create_task()`
- **`ImportError`** (not `ModuleNotFoundError`) when catching optional dependency errors

### Async Rules

```python
# NEVER block the event loop
import time
time.sleep(5)             # blocks everything — never do this in async context
requests.get(url)         # synchronous HTTP — use httpx2, or await run.io_bound(requests.get, url)

# ALWAYS use background_tasks for fire-and-forget coroutines
from nicegui import background_tasks
background_tasks.create(my_coroutine(), name='descriptive-name')

# Exceptions in background tasks reach app.on_exception automatically;
# pass context= so the page's ui.on_exception handlers see them too (since 3.18)
background_tasks.create(do_work(), context=ui.context.client)
```

### Fluent Interface Formatting

When chaining methods, use backslash continuation:

```python
ui.button('Click me') \
    .classes('bg-green text-white') \
    .props('rounded') \
    .on('click', handler)
```

---

## What to Avoid (Summary)

- **Global mutable state** in shared module scope (use `app.storage` instead)
- **Blocking I/O** in async handlers or WebSocket paths
- **`asyncio.create_task()` / `asyncio.ensure_future()`** — use `background_tasks.create()` (keeps a reference so GC won't cancel it, and routes exceptions through NiceGUI's handler)
- **Broad `except:`** without re-raise or proper context
- **Debug `print()`** — use Python `logging` module
- **Raw CSS/JS** when a NiceGUI Python API exists
- **`ui.add_head_html` / `ui.add_body_html`** for things `.classes()`, `.style()`, or `ui.query()` can handle
- **`ui.run_javascript()`** for styling or visibility (use Python API)
- **`NICEGUI_PORT` / `NICEGUI_HOST` environment variables** — internal only and ignored; pass `ui.run(host=..., port=...)`
- **Creating new files** when editing existing ones suffices
- **Over-engineering**: three similar lines beat a premature abstraction

---

## Core Principles for AI Assistants

1. **Python first**: Never reach for CSS, Quasar, or JS unless the Python API is insufficient
2. **Simplicity first**: Prefer simple, direct solutions; avoid over-engineering
3. **Search before inventing**: Look for existing patterns in the codebase before creating new ones
4. **API stability**: New parameters need sensible defaults; avoid breaking changes
5. **Requirements first**: Verify the goal before implementing, especially for tests
6. **Think from first principles**: Question assumptions; find the true nature of the problem

---

_This file is intended for AI assistants working with NiceGUI projects._
_For full API docs see https://nicegui.io/documentation._
_Source: NiceGUI repository — https://github.com/zauberzeug/nicegui_
