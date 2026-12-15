const True = true;
const False = false;
const None = undefined;

let app = undefined;
let mounted_app = undefined;

function initUnoCss() {
  if (window.__unocss_runtime === undefined) return;

  const renderedClasses = new Set();
  let queue = Promise.resolve();
  let isInitialized = false;

  new MutationObserver((mutations) => {
    let newClassesString = "";
    function appendClass(className) {
      if (renderedClasses.has(className)) return;
      renderedClasses.add(className);
      newClassesString += className + " ";
    }
    for (const mutation of mutations) {
      if (mutation.type === "attributes") {
        for (const className of mutation.target.classList) appendClass(className);
      } else if (mutation.type === "childList") {
        for (const node of mutation.addedNodes) {
          if (node.nodeType !== Node.ELEMENT_NODE) continue;
          for (const el of [node, ...node.querySelectorAll("*")]) {
            for (const className of el.classList) appendClass(className);
          }
        }
      }
    }
    if (newClassesString.length === 0) return;
    queue = queue.then(async () => {
      await window.__unocss_runtime.extract(newClassesString);
      if (isInitialized) return;
      for (const style of document.querySelectorAll("style[data-unocss-runtime-layer]"))
        document.head.appendChild(style);
      document.getElementById("app").classList.remove("nicegui-unocss-loading");
      isInitialized = true;
    });
  }).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
}

function applyColors(colors) {
  const quasarColors = [
    "primary",
    "secondary",
    "accent",
    "dark",
    "dark-page",
    "positive",
    "negative",
    "info",
    "warning",
  ];
  let customCSS = "";
  for (let color in colors) {
    if (quasarColors.includes(color)) continue;
    const colorName = color.replaceAll("_", "-");
    const colorVar = "--q-" + colorName;
    document.body.style.setProperty(colorVar, colors[color]);
    customCSS += `.text-${colorName} { color: var(${colorVar}) !important; }\n`;
    customCSS += `.bg-${colorName} { background-color: var(${colorVar}) !important; }\n`;
  }
  if (!customCSS) return;
  const style = document.createElement("style");
  style.innerHTML = customCSS;
  style.dataset.niceguiCustomColors = "";
  document.head.querySelectorAll("[data-nicegui-custom-colors]").forEach((el) => el.remove());
  document.getElementsByTagName("head")[0].appendChild(style);
}

let darkSetter = undefined;

function setDark(dark) {
  if (dark === null) dark = None;
  darkSetter?.(dark);
  document
    .getElementById("nicegui-color-scheme")
    .setAttribute("content", dark === None ? "normal" : dark ? "dark" : "light");
}

function replaceUndefinedAttributes(element) {
  element.class ??= [];
  element.style ??= {};
  element.props ??= {};
  element.text ??= null;
  element.events ??= [];
  // NOTE: these are the defaults omitted by `EventListener.to_dict` in event_listener.py
  element.events.forEach((event) => {
    event.specials ??= [];
    event.modifiers ??= [];
    event.keys ??= [];
    event.args ??= null;
    event.throttle ??= 0;
    event.leading_events ??= true;
    event.trailing_events ??= true;
    event.js_handler ??= null;
  });
  element.update_method ??= null;
  element.slots = {
    default: { ids: element.children || [] },
    ...element.slots,
  };
}

const HTML_ID_PREFIX = "ng-";

function parseHtmlId(htmlId) {
  return htmlId.startsWith(HTML_ID_PREFIX) ? Number(htmlId.slice(HTML_ID_PREFIX.length)) : NaN;
}

function getElement(id) {
  const _id = id instanceof Element ? parseHtmlId(id.id) : id;
  return mounted_app.$refs["r" + _id];
}

function getHtmlElement(id) {
  let id_as_a_string = id.toString();
  if (!id_as_a_string.startsWith(HTML_ID_PREFIX)) {
    id_as_a_string = HTML_ID_PREFIX + id_as_a_string;
  }
  return document.getElementById(id_as_a_string);
}

function runMethod(target, method_name, args) {
  if (typeof target === "object") {
    if (method_name in target) {
      return target[method_name](...args);
    }
  } else {
    const element = getElement(target);
    if (element === null || element === undefined) return;
    if (method_name in element) {
      return element[method_name](...args);
    } else if (method_name in (element.$refs.qRef || [])) {
      return element.$refs.qRef[method_name](...args);
    }
  }
  let msg = `Method "${method_name}" not found.`;
  if (method_name.includes("=>") || method_name.startsWith("(")) {
    msg += " To run arbitrary JavaScript, use ui.run_javascript() instead.";
  }
  logAndEmit("error", msg);
}

function getComputedProp(target, prop_name) {
  if (typeof target === "object" && prop_name in target) {
    return target[prop_name];
  }
  const element = getElement(target);
  if (element === null || element === undefined) return;
  if (prop_name in element) {
    return element[prop_name];
  } else if (prop_name in (element.$refs.qRef || [])) {
    return element.$refs.qRef[prop_name];
  }
}

function emitEvent(event_name, ...args) {
  getElement(0).$emit(event_name, ...args);
}

function logAndEmit(level, message) {
  if (level === "error") {
    console.error(message);
  } else if (level === "warning") {
    console.warn(message);
  } else {
    console.log(message);
  }
  // The socket may not be connected yet (e.g. when called during mounted()), so wait for the handshake.
  const emit = () => {
    if (window.did_handshake) window.socket.emit("log", { client_id: window.clientId, level, message });
    else setTimeout(emit, 10);
  };
  emit();
}

function stringifyEventArgs(args, event_args) {
  const result = [];
  args.forEach((arg, i) => {
    if (event_args !== null && i >= event_args.length) return;
    let filtered = {};
    if (typeof arg !== "object" || arg === null || Array.isArray(arg)) {
      filtered = arg;
    } else {
      for (let k in arg) {
        // ignore "Restricted" fields in Firefox (see #2469)
        if (k == "originalTarget") {
          try {
            arg[k].toString();
          } catch (e) {
            continue;
          }
        }
        if (event_args === null || event_args[i] === null || event_args[i].includes(k)) {
          filtered[k] = arg[k];
        }
      }
    }
    result.push(JSON.stringify(filtered, (k, v) => (v instanceof Node || v instanceof Window ? undefined : v)));
  });
  return result;
}

// Number of the last value change per element. The server returns the last number it has seen with every update,
// so an update with a smaller number is older than the change and must not replace the value (#6603).
const lastChanges = new Map();
let changeCount = 0;
let isApplyingUpdate = false; // changes made meanwhile come from the component itself, e.g. from an input mask
let lostChangeCount = 0; // changes up to this number might not have reached the server, so don't wait for an answer

const waitingCallbacks = new Map();
function throttle(callback, time, leading, trailing, id) {
  if (time <= 0) {
    // execute callback immediately and return
    callback();
    return;
  }
  if (waitingCallbacks.has(id)) {
    if (trailing) {
      // update trailing callback
      waitingCallbacks.set(id, callback);
    }
  } else {
    if (leading) {
      // execute leading callback and set timeout to block more leading callbacks
      callback();
      waitingCallbacks.set(id, null);
    } else if (trailing) {
      // set trailing callback and set timeout to execute it
      waitingCallbacks.set(id, callback);
    }
    if (leading || trailing) {
      // set timeout to remove block and to execute trailing callback
      setTimeout(() => {
        const trailingCallback = waitingCallbacks.get(id);
        if (trailingCallback) trailingCallback();
        waitingCallbacks.delete(id);
      }, 1000 * time);
    }
  }
}

// One component per slot template, so Vue sees the same component type on every render
// and patches the slot in place instead of unmounting and remounting it (#6284).
const slotComponents = new Map();

function renderRecursively(elements, id, propsContext) {
  const element = elements[id];
  if (element === undefined) {
    return;
  }

  const props = {
    id: HTML_ID_PREFIX + id,
    ref: "r" + id,
    key: id, // HACK: workaround for #600 and #898
    class: element.class.join(" ") || undefined,
    style: Object.keys(element.style).length ? element.style : undefined,
    ...element.props,
  };
  Object.entries(props).forEach(([key, value]) => {
    if (key.startsWith(":")) {
      if (typeof value !== "string") {
        // parsed lists and dicts are values, not JS expressions (#6493)
        props[key.substring(1)] = value;
        delete props[key];
        return;
      }
      try {
        try {
          props[key.substring(1)] = new Function("props", `return (${value})`)(propsContext);
        } catch (e) {
          props[key.substring(1)] = eval(value);
        }
        delete props[key];
      } catch (e) {
        console.error(`Error while converting ${key} attribute to function:`, e);
      }
    }
  });
  // the element registers this listener first, before any listener of the user for the same event
  const valueEvent = element.value_prop && `update:${Vue.camelize(element.value_prop)}`;
  const valueListener = valueEvent && element.events.find((event) => event.type === valueEvent);
  element.events.forEach((event) => {
    let event_name = "on" + event.type[0].toLocaleUpperCase() + event.type.substring(1);
    event.specials.forEach((s) => (event_name += s[0].toLocaleUpperCase() + s.substring(1)));

    const emit = (...args) => {
      const change = {};
      if (event === valueListener) {
        // with `debounce`, a mask changes the value later; if the server ignores and answers that, it would never stop
        const isIgnored = element.props.disable || element.class.includes("hidden");
        if (!isApplyingUpdate && !(element.props.mask && isIgnored)) {
          if (element.change_id && element.change_id === lastChanges.get(String(id))) change.answered = true;
          change.change_id = ++changeCount;
          lastChanges.set(String(id), changeCount);
        }
        if (element.value_prop === "model-value") element.props["model-value"] = args[0];
        // components with their own value prop already show the new value and only need it when they are remounted
        else Vue.toRaw(element).client_value = args[0];
      }
      const emitter = () =>
        window.socket.emit("event", {
          id: id,
          client_id: window.clientId,
          listener_id: event.listener_id,
          args: stringifyEventArgs(args, event.args),
          ...change,
        });
      const delayed_emitter = () => {
        if (window.did_handshake) emitter();
        else setTimeout(delayed_emitter, 10);
      };
      throttle(delayed_emitter, event.throttle, event.leading_events, event.trailing_events, event.listener_id);
    };

    let handler;
    if (event.js_handler) {
      const props = propsContext; // make `props` accessible from inside the event handler
      handler = eval(event.js_handler);
    } else {
      handler = emit;
    }

    handler = Vue.withModifiers(handler, event.modifiers);
    handler = event.keys.length ? Vue.withKeys(handler, event.keys) : handler;
    if (props[event_name]) {
      props[event_name].push(handler);
    } else {
      props[event_name] = [handler];
    }
  });
  const slots = {};
  Object.entries(element.slots).forEach(([name, data]) => {
    slots[name] = (props) => {
      const rendered = [];
      if (data.template) {
        if (!slotComponents.has(data.template)) {
          slotComponents.set(data.template, {
            props: { props: { type: Object, default: () => ({}) } },
            template: data.template,
          });
        }
        rendered.push(Vue.h(slotComponents.get(data.template), { props: props }));
      }
      if (name === "default" && element.text !== null) {
        rendered.push(element.text);
      }
      for (const id of data.ids) {
        rendered.push(renderRecursively(elements, id, props || propsContext));
      }
      return rendered;
    };
  });
  return Vue.h(app.config.isNativeTag(element.tag) ? element.tag : Vue.resolveComponent(element.tag), props, slots);
}

function runJavascript(code, request_id) {
  new Promise((resolve) => resolve(eval(code)))
    .catch((reason) => {
      if (reason instanceof SyntaxError) return eval(`(async() => {${code}})()`);
      else throw reason;
    })
    .then((result) => {
      if (request_id) {
        window.socket.emit("javascript_response", { request_id, client_id: window.clientId, result });
      }
    });
}

function download(src, filename, mediaType, prefix) {
  const anchor = document.createElement("a");
  if (typeof src === "string") {
    anchor.href = src.startsWith("/") ? prefix + src : src;
  } else {
    anchor.href = URL.createObjectURL(new Blob([src], { type: mediaType }));
  }
  anchor.target = "_blank";
  anchor.download = filename || "";
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  if (typeof src !== "string") {
    URL.revokeObjectURL(anchor.href);
  }
}

function ack() {
  if (!window.did_handshake) return;
  if (window.ackedMessageId >= window.nextMessageId) return;
  window.socket.emit("ack", {
    client_id: window.clientId,
    next_message_id: window.nextMessageId,
  });
  window.ackedMessageId = window.nextMessageId;
}

function createRandomUUID() {
  try {
    return crypto.randomUUID();
  } catch (e) {
    // https://stackoverflow.com/a/2117523/3419103
    return "10000000-1000-4000-8000-100000000000".replace(/[018]/g, (c) =>
      (+c ^ (crypto.getRandomValues(new Uint8Array(1))[0] & (15 >> (+c / 4)))).toString(16),
    );
  }
}

const OLD_TAB_ID = sessionStorage.__nicegui_tab_closed === "false" ? sessionStorage.__nicegui_tab_id : null;
const TAB_ID =
  !sessionStorage.__nicegui_tab_id || sessionStorage.__nicegui_tab_closed === "false"
    ? (sessionStorage.__nicegui_tab_id = createRandomUUID())
    : sessionStorage.__nicegui_tab_id;
sessionStorage.__nicegui_tab_closed = "false";
window.onbeforeunload = function () {
  sessionStorage.__nicegui_tab_closed = "true";
};

function createApp(elements, options) {
  Object.entries(elements).forEach(([_, element]) => replaceUndefinedAttributes(element));
  setInterval(() => ack(), 3000);
  initUnoCss();
  return (app = Vue.createApp({
    data() {
      return {
        elements,
      };
    },
    render() {
      return renderRecursively(this.elements, 0);
    },
    mounted() {
      mounted_app = this;
      window.documentId = createRandomUUID();
      window.clientId = options.query.client_id;
      const url = (window.location.protocol === "https:" ? "wss://" : "ws://") + window.location.host;
      window.path_prefix = options.prefix;
      window.nextMessageId = options.query.next_message_id;
      window.ackedMessageId = -1;
      options.query.document_id = window.documentId;
      options.query.tab_id = TAB_ID;
      options.query.old_tab_id = OLD_TAB_ID;
      const transportNames =
        document.prerendering === true ? ["polling", ...options.transports] : options.transports;
      window.socket = io(url, {
        path: `${options.prefix}/_nicegui_ws/socket.io`,
        query: options.query,
        extraHeaders: options.extraHeaders,
        transports: [...transportNames], // copy because socket.io replaces the names with transport classes in place
        tryAllTransports: true, // if the WebSocket fails with an error, try polling within the same attempt (see #5802)
      });
      let usePollingFallback = transportNames[0] === "websocket" && transportNames.includes("polling");
      window.socket.io.on("reconnect_attempt", () => {
        // keep the otherwise-frozen reconnect query in sync to avoid triggering a reload (see #6019)
        options.query.next_message_id = window.nextMessageId;
      });
      window.did_handshake = false;
      let skipAuthProbe = false; // while probing, or once the page answered without an auth wall since the last connect
      const messageHandlers = {
        connect: () => {
          skipAuthProbe = false;
          function wrapFunction(originalFunction) {
            const MAX_WEBSOCKET_MESSAGE_SIZE = 1000000 - 100; // 1MB without 100 bytes of slack for the message header
            return function (...args) {
              const msg = args[0];
              if (typeof msg === "string" && msg.length > MAX_WEBSOCKET_MESSAGE_SIZE) {
                const errorMessage = `Payload size ${msg.length} exceeds the maximum allowed limit.`;
                console.error(errorMessage);
                lostChangeCount = changeCount; // the server never sees the change
                args[0] = `42["log",{"client_id":"${window.clientId}","level":"error","message":"${errorMessage}"}]`;
                clearTimeout(window.tooLongMessageTimerId);
                const popup = document.getElementById("too_long_message_popup");
                popup.ariaHidden = false;
                window.tooLongMessageTimerId = setTimeout(() => (popup.ariaHidden = true), 5000);
              }
              return originalFunction.call(this, ...args);
            };
          }
          const transport = window.socket.io.engine.transport;
          if (transport?.ws?.send) transport.ws.send = wrapFunction(transport.ws.send);
          if (transport?.doWrite) transport.doWrite = wrapFunction(transport.doWrite);

          function finishHandshake(ok) {
            if (!ok) {
              console.log("reloading because handshake failed for clientId " + window.clientId);
              window.location.reload();
            }
            window.did_handshake = true;
            document.getElementById("popup").ariaHidden = true;
          }

          if (options.query.implicit_handshake) {
            finishHandshake(true);
          } else {
            if (window.did_handshake) lostChangeCount = changeCount; // buffered changes were sent before this handshake
            window.socket.emit("handshake", options.query, finishHandshake);
          }
        },
        connect_error: (err) => {
          if (err.message == "timeout") {
            if (usePollingFallback) {
              // the WebSocket might be blocked (e.g. by a proxy or https://bugs.webkit.org/show_bug.cgi?id=302823),
              // so we retry with polling first and let socket.io reconnect automatically (see #5802)
              usePollingFallback = false;
              console.log("connection timed out, falling back to polling");
              window.socket.io.opts.transports = ["polling", "websocket"];
              return;
            }
            console.log("reloading because connection timed out");
            window.location.reload(); // see https://github.com/zauberzeug/nicegui/issues/198
          } else if (err.message == "Implicit handshake failed") {
            console.log("reloading because implicit handshake failed for clientId " + window.clientId);
            window.location.reload();
          } else if (!skipAuthProbe) {
            // the error is indistinguishable from an outage, so probe the page before reloading (see #6289)
            skipAuthProbe = true;
            fetch(window.location.href, { headers: { "NiceGUI-Check": "connect_error" }, redirect: "manual" })
              .then((response) => {
                response.body?.cancel();
                if (response.status >= 500) skipAuthProbe = false; // the page can't be served right now, so probe again on the next error
                if (window.socket.connected) return; // recovered while probing
                if (response.type !== "opaqueredirect" && ![401, 403].includes(response.status)) return; // not an auth wall
                console.log("reloading because the connection was rejected: " + err.message);
                window.location.reload();
              })
              .catch(() => (skipAuthProbe = false)); // the origin is unreachable, so probe again on the next error
          }
        },
        try_reconnect: async () => {
          document.getElementById("popup").ariaHidden = false;
          await fetch(window.location.href, { headers: { "NiceGUI-Check": "try_reconnect" } });
          console.log("reloading because reconnect was requested");
          window.location.reload();
        },
        disconnect: () => {
          lostChangeCount = changeCount; // changes sent just before might be lost
          document.getElementById("popup").ariaHidden = false;
        },
        load_js_components: async (msg) => {
          const urls = msg.components.map((c) => `${options.prefix}/_nicegui/${options.version}/components/${c.key}`);
          const imports = await Promise.all(urls.map((url) => import(url)));
          msg.components.forEach((c, i) => app.component(c.tag, imports[i].default));
        },
        update: async (msg) => {
          isApplyingUpdate = true; // reset after the message has been processed
          const remountedElements = {};
          for (const [id, element] of Object.entries(msg)) {
            if (element === null) continue;
            if (!(id in this.elements)) continue;
            if (id === "0") continue; // the layout's event props are refreshed without remounting (see #6248)
            const oldListenerIds = new Set((this.elements[id]?.events || []).map((ev) => ev.listener_id));
            if (element.events?.some((e) => !oldListenerIds.has(e.listener_id))) {
              remountedElements[id] = this.elements[id];
              delete this.elements[id];
            }
          }
          if (Object.keys(remountedElements).length > 0) {
            logAndEmit("warning", "Event listeners changed after initial definition. Re-rendering affected elements.");
            await this.$nextTick();
          }

          for (const [id, element] of Object.entries(msg)) {
            if (element === null) {
              delete this.elements[id];
              lastChanges.delete(id);
              continue;
            }
            replaceUndefinedAttributes(element);
            if (lastChanges.get(id) > Math.max(element.change_id ?? 0, lostChangeCount)) {
              (element.preserved_props ??= []).push(element.value_prop);
            }
            const previousElement = this.elements[id] ?? remountedElements[id];
            for (const prop of element.preserved_props ?? []) {
              if (previousElement && prop in previousElement.props) {
                element.props[prop] = previousElement.props[prop];
              }
            }
            if (element.value_prop && element.preserved_props?.includes(element.value_prop)) {
              element.update_method = null; // the component keeps showing its current value
              if (previousElement?.client_value !== undefined) {
                element.client_value = previousElement.client_value;
                if (id in remountedElements) element.props[element.value_prop] = element.client_value;
              }
            }
            delete element.preserved_props;
            this.elements[id] = element;
          }

          await this.$nextTick();
          for (const [id, element] of Object.entries(msg)) {
            if (element?.update_method) {
              try {
                getElement(id)?.[element.update_method]?.();
              } catch (e) {
                console.error(e); // and continue with the other elements
              }
            }
          }
          await this.$nextTick();
        },
        run_javascript: (msg) => runJavascript(msg.code, msg.request_id),
        open: (msg) => {
          const url = msg.path.startsWith("/") ? options.prefix + msg.path : msg.path;
          const target = msg.new_tab ? "_blank" : "_self";
          window.open(url, target);
        },
        download: (msg) => download(msg.src, msg.filename, msg.media_type, options.prefix),
        notify: (msg) => Quasar.Notify.create(msg),
      };
      const socketMessageQueue = [];
      let isProcessingSocketMessage = false;
      for (const [event, handler] of Object.entries(messageHandlers)) {
        window.socket.on(event, async (...args) => {
          if (args.length > 0 && args[0]._id !== undefined) {
            const message_id = args[0]._id;
            if (message_id < window.nextMessageId) return;
            window.nextMessageId = message_id + 1;
            delete args[0]._id;
          }
          socketMessageQueue.push(() => handler(...args));
          if (!isProcessingSocketMessage) {
            isProcessingSocketMessage = true;
            while (socketMessageQueue.length > 0) {
              try {
                await socketMessageQueue.shift()();
              } catch (e) {
                console.error(e);
              } finally {
                isApplyingUpdate = false;
              }
            }
            isProcessingSocketMessage = false;
          }
        });
      }
    },
  }));
}

// HACK: remove Quasar's rules for divs in QCard (#2265, #2301)
for (const importRule of document.styleSheets[0].cssRules) {
  if (importRule instanceof CSSImportRule && /quasar/.test(importRule.styleSheet?.href)) {
    for (const rule of Array.from(importRule.styleSheet.cssRules)) {
      if (rule instanceof CSSStyleRule && /\.q-card > div/.test(rule.selectorText)) {
        rule.selectorText = ".nicegui-card-tight" + rule.selectorText;
      }
    }
  }
}
