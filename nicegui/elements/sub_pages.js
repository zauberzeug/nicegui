function getPathPrefix() {
  return window.path_prefix || "";
}

function getCurrentPath() {
  return window.location.pathname + window.location.search + window.location.hash;
}

function stripPathPrefix(path) {
  const prefix = getPathPrefix();
  const rest = path.substring(prefix.length);
  // the prefix has to end with a path segment, so "/gui" is not a prefix of "/guide"
  const endsWithSegment = prefix.endsWith("/") || /^([/?#]|$)/.test(rest);
  return path.startsWith(prefix) && endsWithSegment ? rest : path;
}

function getCleanCurrentPath() {
  return stripPathPrefix(getCurrentPath());
}

function buildFullPath(cleanPath) {
  return getPathPrefix() + cleanPath;
}

function handleStateEvent(event) {
  const cleanPath = event.state?.page || getCleanCurrentPath();
  emitEvent("sub_pages_open", cleanPath);
}

function decodeFragment(fragment) {
  try {
    return decodeURIComponent(fragment);
  } catch {
    return fragment; // not a valid encoding, e.g. a single "%"
  }
}

function findFragmentTarget(fragment) {
  // like the browser, look for the fragment as written in the URL first and then for the decoded one
  return [fragment, decodeFragment(fragment)]
    .map((name) => document.getElementById(name) || document.querySelector(`a[name=${JSON.stringify(name)}]`))
    .find(Boolean);
}

function handleFragmentNavigation(href, targetUrl) {
  const fragmentName = targetUrl.hash.substring(1);
  const target = findFragmentTarget(fragmentName);
  if (!target) return false;

  target.scrollIntoView({ behavior: "smooth" });
  const cleanHref = stripPathPrefix(href);
  history.pushState({ page: cleanHref }, "", buildFullPath(cleanHref));
  return true;
}

window.addEventListener("popstate", handleStateEvent);
window.addEventListener("pushstate", handleStateEvent);

document.addEventListener("click", (e) => {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
  const a = e.target.closest("a[href]");
  if (a && a.target !== "_blank" && !a.hasAttribute("download")) {
    const href = a.getAttribute("href");
    if (href.startsWith("/")) {
      e.preventDefault();

      const currentPath = getCleanCurrentPath();
      const targetUrl = new URL(href, window.location.origin);
      const targetPath = stripPathPrefix(targetUrl.pathname + targetUrl.search);

      // Handle same-page fragment navigation
      if (currentPath === targetPath && targetUrl.hash) {
        if (handleFragmentNavigation(href, targetUrl)) {
          return;
        }
      }

      // Regular page navigation
      emitEvent("sub_pages_navigate", stripPathPrefix(href));
    }
  }
});

export default {
  template: `<div><slot></slot></div>`,
  mounted() {
    // the browser's native fragment scrolling can fire before Vue has rendered the target, so we scroll explicitly
    const fragmentName = window.location.hash.substring(1);
    if (fragmentName) {
      findFragmentTarget(fragmentName)?.scrollIntoView();
    }
  },
};
