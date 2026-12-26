from nicegui import ui

from . import doc

doc.title('Security Best Practices')


doc.text('Security Model', '''
    NiceGUI provides secure defaults and built-in protections, but **developers must write secure code**.
    Not all UI components can safely handle untrusted input,
    so understanding which ones require validation is essential.

    **The framework provides:**

    - Secure defaults where possible
    - Built-in protection mechanisms
    - Timely vulnerability fixes

    **Developers are responsible for:**

    - Reviewing application logic for unsafe patterns
    - Keeping sanitization enabled for untrusted content
    - Validating user input where necessary
    - Keeping NiceGUI up to date
''')


@doc.demo('Safe Input Parsing', '''
    NiceGUI applications are Python code, and many security issues stem from unsafe Python patterns.
    Reviewing your application logic can reveal vulnerabilities that should never reach production.

    For example, use `ast.literal_eval()` to safely parse user input into Python data structures:
''')
def safe_input_parsing_demo():
    import ast

    def evaluate_safely():
        try:
            value = ast.literal_eval(user_input.value)
            ui.notify(f'Result: {value}')
        except (ValueError, SyntaxError):
            ui.notify('Invalid Python literal', type='negative')

    user_input = ui.input('Enter Python literal', placeholder='[1, 2]')
    ui.button('Parse', on_click=evaluate_safely)


doc.text('', '''
    **Never do this:**
    ```python
    value = eval(user_input.value)  # Can execute arbitrary Python code!
    ```
''')


@doc.demo('Component Selection', '''
    Choosing the right component reduces the need for manual validation.

    **Secure by default** (with `sanitize=True`, which is the default where applicable):

    - `ui.html()`,
    - `ui.markdown()`,
    - `ui.chat_message()`,
    - `ui.interactive_image()` (its `content`),
    - `ui.editor()`
    - Other elements with a well-defined purpose that the framework can protect automatically.

    **Require developer validation** (the framework cannot distinguish safe from unsafe values):

    - `ui.navigate.to()`,
    - `ui.link()`,
    - `element.style()`,
    - the `source` of `ui.image()`, `ui.interactive_image()`, `ui.audio()` and `ui.video()`,
    - `ui.download()`

    **Never use with untrusted input:**

    - `ui.add_head_html()`,
    - `ui.add_body_html()`,
    - `ui.add_css()`,
    - `ui.run_javascript()`
''')
def component_security_overview_demo():
    username = ui.input('Enter name')

    ui.label().bind_text_from(username, 'value')
    ui.markdown().bind_content_from(username, 'value')


doc.text('', '''
    **Never do this:**
    ```python
    ui.add_body_html(f"<div>Welcome {username}</div>")  # XSS: "<img src=x onerror=alert(1)>"
    ui.add_head_html(f"<script>alert('{username}')</script>")  # XSS: "');alert(1);//"
    ```
''')


@doc.demo('URL Validation', '''
    NiceGUI does not validate URL schemes because `javascript:` URLs have legitimate uses.
    When accepting URLs from user input, validate the scheme to prevent `javascript:` injection:
''')
def url_validation_demo():
    from urllib.parse import urlparse

    def has_safe_scheme(url: str) -> bool:
        return urlparse(url.strip()).scheme in ('', 'http', 'https')

    def open_link(url: str) -> None:
        if has_safe_scheme(url):
            ui.navigate.to(url)
        else:
            ui.notify('Invalid or unsafe URL', type='negative')

    def show_link(url: str) -> None:
        if has_safe_scheme(url):
            ui.link(target=url)
        else:
            ui.notify('Invalid or unsafe URL', type='negative')

    user_url = ui.input('Enter URL', placeholder='javascript:alert(1)')
    ui.button('Navigate', on_click=lambda: open_link(user_url.value))
    ui.button('Show link', on_click=lambda: show_link(user_url.value))


doc.text('', '''
    **Never do this:**
    ```python
    ui.navigate.to(user_url.value)  # Allows javascript: URL injection!
    ui.link(user_url.value)  # Renders javascript: URLs without validation!
    ```
''')


@doc.demo('Local File Paths', '''
    Media elements like `ui.image()`, `ui.interactive_image()`, `ui.audio()` and `ui.video()`
    as well as `ui.download()` accept a URL or a local file path as their source.
    A string that names an existing file on the server is treated as a path,
    and NiceGUI serves that file to the browser.

    When the source comes from user input, a query parameter or a database record,
    make sure it is the kind of value you expect.
    If you expect a URL, require an `http` or `https` scheme and a host.
    The scheme check from the previous section is not enough here,
    because it accepts relative URLs like `/etc/passwd` or `//etc/passwd`, which are valid local paths as well.
''')
def local_file_paths_demo():
    from urllib.parse import urlparse

    def is_web_url(url: str) -> bool:
        parsed = urlparse(url.strip())
        return parsed.scheme in ('http', 'https') and bool(parsed.netloc)

    def show_image(url: str) -> None:
        if is_web_url(url):
            image.set_source(url)
        else:
            ui.notify('Only http and https URLs are allowed', type='negative')

    user_url = ui.input('Enter image URL', placeholder='/etc/passwd')
    ui.button('Show image', on_click=lambda: show_image(user_url.value))
    image = ui.image().classes('w-64')


doc.text('', '''
    If you expect a file, resolve the path and check that it lies within the directory you intend to serve:
    ```python
    path = (MEDIA_DIR / filename).resolve()
    if path.is_relative_to(MEDIA_DIR.resolve()) and path.is_file():
        ui.image(path)
    ```

    For downloads, call `ui.download.file()` or `ui.download.from_url()` explicitly instead of `ui.download()`,
    so a string is never interpreted as the other kind of source.

    **Never do this:**
    ```python
    ui.image(request.query_params['src'])  # Serves any file the server can read, e.g. "/app/.env"!
    ```
''')


@doc.demo('CSS Injection', '''
    Element style properties are not escaped because the framework cannot distinguish legitimate CSS
    from [CSS data exfiltration techniques](https://portswigger.net/research/blind-css-exfiltration).
    Validate style values before applying user input:
''')
def css_injection_demo():
    import re

    def is_safe_color(color: str) -> bool:
        hex_pattern = r'^#[0-9a-fA-F]+$'
        rgb_pattern = r'^rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)$'
        return bool(re.match(hex_pattern, color) or re.match(rgb_pattern, color))

    def apply_color():
        if is_safe_color(user_color.value):
            label.style['color'] = user_color.value
        else:
            ui.notify('Invalid color', type='negative')

    user_color = ui.input('Enter color', placeholder='#0000ff')
    label = ui.label('Sample text')
    ui.button('Apply Color', on_click=apply_color)


doc.text('', '''
    **Never do this:**
    ```python
    label.style['color'] = user_color.value  # Allows CSS injection and data exfiltration
    ```
''')


doc.text('Values From the Browser', '''
    Every value that arrives from the browser is untrusted input.
    Client-side constraints like an input's `maxlength`, a number's `min` and `max` or a select's options
    are a convenience for the user, not validation:
    an attacker can send arbitrary values to the server, bypassing the browser entirely.

    This matters most when one user's input is shown to other users,
    e.g. when binding an element's value to `app.storage.general`.
    `ui.editor()` sanitizes the HTML it displays by default,
    but its value on the server is still whatever the browser sent.
    Sanitize or validate such values on the server, e.g. in an `on_change` handler,
    before they are stored or passed on.
''')


doc.text('Hidden and Disabled Elements', '''
    Elements which are hidden (`visible = False`) or disabled (`disable()`) ignore events from the client:
    a click on a disabled button or an upload to a hidden `ui.upload` is rejected on the server,
    even if the element has been re-enabled in the browser's developer tools.

    This check only covers the element itself.
    It does not look at the element's ancestors, so an element inside a hidden container still accepts events.
    It also does not know about closed dialogs, inactive tab panels or collapsed expansions, whose content stays reachable.

    For `ui.upload` the check happens when the upload starts.
    An upload which is already in progress may still complete and call its handlers,
    even if the element is disabled, hidden or deleted in the meantime.
    If that matters, e.g. for a deadline or a single submission,
    check the condition again in the `on_upload` or `on_multi_upload` handler which processes the files.

    Therefore, do not use visibility as access control.
    If a user is not allowed to trigger an action, do not create the element for them in the first place,
    and check the permission again in the handler if the action is sensitive.
''')


doc.text('Client-Side Secrets', '''
    NiceGUI assigns each client session a unique `client_id` (a random UUID).

    **Where `client_id` comes from: Pages are the only issuer.**

    Rendering a page mints a fresh `client_id` and embeds it in the response HTML,
    whose elements define what capabilities the `client_id` has.

    - Gate important pages with authentication (middleware redirect, login check, etc.),
      such that unauthenticated visitors never receive a `client_id` that grants access to protected functionality.
    - Besides authentication, guard against side-channel leaks of an authenticated user's HTML (XSS, browser cache exposure).

    **Where `client_id` is consumed: NiceGUI internals under `/_nicegui/`.**

    - Per-client routes carry the `client_id` (in the URL or in the Socket.IO message payload) and treat it as the session token.
      This includes the Socket.IO transport and the `ui.upload()` POST endpoint, alongside any other dynamically registered per-client route.
      Other `/_nicegui/` routes (libraries, components, static and auto-mounted assets) serve public assets and are not per-client.
    - There is no separate authentication layer on the per-client routes.
      Protecting the page that mints the `client_id` is what protects them.

    Hence, a client session is considered **compromised** if either the `client_id` or client-side cookies are exposed to an attacker.

    **To protect client sessions:**

    - **Serve pages over HTTPS** in production to prevent traffic sniffing.
    - **Never let a shared cache store page responses.**
      Each page embeds a fresh `client_id`,
      so a CDN, reverse-proxy cache, or any other intermediary that caches the HTML breaks the security model two ways:
      it hands one visitor's session token to everyone who hits that cache entry,
      and it turns any reflected input into a cache-poisoning vector —
      a single malicious request can store attacker-controlled HTML (XSS, phishing, defacement)
      that is then served to every subsequent visitor.
      NiceGUI sends `Cache-Control: no-store` on pages for exactly this reason —
      do not override or strip it (e.g. a blanket "cache everything" rule).
      This is the shared-cache counterpart to the private browser-cache leak noted above.
    - **Do not serve untrusted content** from the same origin
      (e.g. serving user-uploaded HTML files could leak secrets via JavaScript).
    - **Do not expose `client_id`** in logs, URLs, or API responses visible to other users.
    - **Treat `client_id` like a session token**: anyone who knows it can send events on behalf of that client.
    - **Secure pages, not `/_nicegui/`**: protect where the credential is issued, not where it is consumed.

    **Not every random ID is a secret.**

    NiceGUI mints a random UUID for several different jobs, and they do not all carry the same authority:

    - **Public by design**: event listener, Leaflet layer and scene object IDs travel to the browser in plain sight.
      They only need to be unique, and knowing one grants nothing.
    - **A bearer capability**: the `client_id` above,
      and the tab ID that keys `app.storage.tab` (minted by the browser and sent with the connection, not issued by the server).
      Anyone who knows one can act as that client or read and write that tab's storage,
      so both need the protections listed above.
    - **A storage key**: the `app.storage.user` ID lives in a session cookie signed with your `storage_secret`.
      The signature is the access boundary there, not the ID,
      so guessing the ID alone does not unlock another user's storage.

    Only the second class needs protecting as a secret.
    Randomness is not what fails in practice — leakage is, which is what the practices above guard against.
''')


doc.text('Examples Are Starting Points', '''
    NiceGUI ships a number of [examples](/examples).
    They demonstrate one specific mechanism (authentication, file upload, terminal, etc.) in the smallest runnable form.
    They are **not** production templates and may intentionally omit hardening that your deployment requires.

    Before using an example as the basis for a real application:

    - **Read every line and understand why it is there.**
      A pattern that is safe in a local demo may be unsafe behind a public URL.
    - **Re-evaluate every threat-model assumption.**
      The `xterm` example, for instance, wires a browser to a Bash PTY by design.
      Its purpose is to demo the integration, not to be exposed on the open internet.
    - **Adapt the authentication example to your needs.**
      It illustrates session-based auth at the page level, which is the recommended pattern.
      But production apps typically need rate limiting, CSRF protections for any state-changing endpoints you add,
      password hashing, and audit logging — none of which the example provides.
    - **Validate uploaded content server-side.**
      The `ui.upload()` element enforces `max_file_size`, `max_total_size`, `max_files`, and `multiple` in the browser only.
      If your `on_upload` handler writes to disk or processes the file, also validate size and type on the server.
      The handler only runs once the file has been received,
      so limit request sizes and rates in front of the application, e.g. with `client_max_body_size` and `limit_req` in nginx.
    - **Treat reload mode (`reload=True`) as developer-only.**
      Auto-reload watches the working directory and re-imports changed files.
      This is convenient locally, but not appropriate for production.

    Examples are starting points, not finished products.
    Anything you ship is yours to maintain.
''')


doc.text('Additional Resources', '''
    **Security Advisories:**

    - [NiceGUI Security Advisories](https://github.com/zauberzeug/nicegui/security/advisories)

    **External Resources:**

    - [OWASP Top 10](https://owasp.org/www-project-top-ten/)
    - [OWASP XSS Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html)
    - [DOMPurify](https://github.com/cure53/DOMPurify)

    **Key Principles:**

    1. Keep sanitization enabled (the default)
    2. Validate URL schemes (the framework does not restrict them)
    3. Validate media sources and download targets (a string naming an existing file is served as a file)
    4. Validate CSS values (the framework does not escape them)
    5. Only disable sanitization for trusted content you control
    6. Apply defense in depth (iframe-blocking headers, input validation)
    7. Keep NiceGUI up to date
''')
