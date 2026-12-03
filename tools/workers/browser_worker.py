"""Browser automation worker (Phase 8).

A long-lived Playwright/Chromium session driven over the JSON-line protocol.
Started lazily by the execution engine as ``python -m tools.workers.browser_worker``
with ``PLAYWRIGHT_BROWSERS_PATH`` pointing at the local browser bundle.

Set ``NEXUS_BROWSER_HEADLESS=0`` (or pass ``headless: false`` to the ``launch``
action) to show the browser window; the default is headless (lighter on this
CPU-only machine).

Safety notes baked into this worker:

* password field values are **never** returned to the caller;
* downloads and screenshots are confined to the workspace;
* console/page/network errors are collected (bounded) for error detection.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .protocol import serve

_HEADLESS = os.environ.get("NEXUS_BROWSER_HEADLESS", "1").strip() not in {"0", "false", "no"}
_DEFAULT_TIMEOUT_MS = int(os.environ.get("NEXUS_BROWSER_ACTION_TIMEOUT", "20000"))
_ARTIFACT_DIR = Path.cwd() / "outputs" / "artifacts"
_MAX_ERRORS = 50

_ELEMENT_JS = """(el) => ({
    tag: (el.tagName || '').toLowerCase(),
    text: (el.innerText || el.textContent || '').trim().slice(0, 200),
    id: el.id || null,
    name: el.getAttribute ? el.getAttribute('name') : null,
    type: el.getAttribute ? el.getAttribute('type') : null,
    href: el.getAttribute ? el.getAttribute('href') : null,
    placeholder: el.getAttribute ? el.getAttribute('placeholder') : null,
    value: (el.type === 'password') ? null : (el.value || null),
    disabled: el.disabled === true,
})"""

_INSPECT_JS = """(limit) => {
    const links = Array.from(document.querySelectorAll('a[href]')).slice(0, limit)
        .map(a => ({text: (a.innerText || '').trim().slice(0, 120), href: a.href}));
    const forms = Array.from(document.querySelectorAll('form')).slice(0, limit).map(f => ({
        action: f.getAttribute('action'),
        method: (f.getAttribute('method') || 'get').toLowerCase(),
        fields: Array.from(f.querySelectorAll('input,select,textarea'))
            .map(i => i.getAttribute('name') || i.id || i.getAttribute('type'))
            .filter(Boolean).slice(0, 50),
    }));
    const headings = Array.from(document.querySelectorAll('h1,h2,h3')).slice(0, limit)
        .map(h => ({level: h.tagName.toLowerCase(), text: (h.innerText || '').trim().slice(0, 160)}));
    const meta = {};
    document.querySelectorAll('meta[name],meta[property]').forEach(m => {
        const k = m.getAttribute('name') || m.getAttribute('property');
        if (k && !(k in meta)) meta[k] = (m.getAttribute('content') || '').slice(0, 200);
    });
    return {
        title: document.title,
        url: location.href,
        links,
        forms,
        headings,
        meta,
        password_fields: document.querySelectorAll('input[type=password]').length,
    };
}"""


def _artifact_path(name: str) -> Path:
    """Resolve a workspace-relative path, creating parents."""
    candidate = Path(name)
    if candidate.is_absolute():
        raise ValueError("Artifact path must be workspace-relative.")
    root = Path.cwd().resolve()
    target = (root / candidate).resolve()
    if root not in target.parents and target != root:
        raise ValueError("Artifact path escapes the workspace.")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _looks_like_selector(key: str) -> bool:
    return any(token in key for token in ("#", ".", "[", ">", ":", " "))


def _trim(values: list, limit: int = _MAX_ERRORS) -> None:
    if len(values) > limit:
        del values[:-limit]


class BrowserSession:
    """Owns one Chromium context and maps actions onto it."""

    def __init__(self) -> None:
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._shot_count = 0
        self._console: list[dict] = []
        self._page_errors: list[dict] = []
        self._failed_requests: list[dict] = []

    # -- lifecycle --------------------------------------------------------
    def _ensure_page(self):
        if self._page is not None:
            return self._page
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - dependency missing
            raise RuntimeError(
                "Playwright is not installed; run 'pip install playwright' and "
                "'playwright install chromium'."
            ) from exc
        if self._playwright is None:
            self._playwright = sync_playwright().start()
        if self._browser is None:
            self._browser = self._playwright.chromium.launch(headless=_HEADLESS)
        if self._context is None:
            self._context = self._browser.new_context()
        page = self._context.new_page()
        page.set_default_timeout(_DEFAULT_TIMEOUT_MS)
        self._attach(page)
        self._page = page
        return page

    def _ensure_context(self):
        self._ensure_page()
        return self._context

    def _attach(self, page) -> None:
        def on_console(message):
            if message.type in {"error", "warning"}:
                self._console.append({"type": message.type, "text": message.text[:500]})
                _trim(self._console)

        def on_page_error(exc):
            self._page_errors.append({"error": str(exc)[:500]})
            _trim(self._page_errors)

        def on_request_failed(request):
            self._failed_requests.append(
                {"url": request.url, "failure": str(request.failure)[:200]}
            )
            _trim(self._failed_requests)

        page.on("console", on_console)
        page.on("pageerror", on_page_error)
        page.on("requestfailed", on_request_failed)

    def launch(self, params: dict) -> dict:
        global _HEADLESS
        if "headless" in params:
            _HEADLESS = bool(params["headless"])
        self.close({})
        self._ensure_page()
        return {"summary": f"Browser launched (headless={_HEADLESS}).", "headless": _HEADLESS}

    def close(self, params: dict) -> dict:
        for closer in (
            lambda: self._browser.close() if self._browser else None,
            lambda: self._playwright.stop() if self._playwright else None,
        ):
            try:
                closer()
            except Exception:  # noqa: BLE001 - best-effort teardown
                pass
        self._playwright = None
        self._browser = None
        self._context = None
        self._page = None
        self._console.clear()
        self._page_errors.clear()
        self._failed_requests.clear()
        return {"summary": "Browser closed."}

    # -- navigation -------------------------------------------------------
    def navigate(self, params: dict) -> dict:
        url = params.get("url")
        if not url:
            raise ValueError("navigate requires a 'url' parameter.")
        page = self._ensure_page()
        wait_until = params.get("wait_until", "load")
        timeout = int(params.get("timeout", _DEFAULT_TIMEOUT_MS))
        response = page.goto(url, wait_until=wait_until, timeout=timeout)
        status = response.status if response is not None else None
        return {
            "summary": f"Navigated to {page.url} (title: {page.title()!r}, status={status}).",
            "url": page.url,
            "title": page.title(),
            "status": status,
        }

    def reload(self, params: dict) -> dict:
        page = self._ensure_page()
        page.reload(wait_until=params.get("wait_until", "load"))
        return {"summary": f"Reloaded {page.url}.", "url": page.url, "title": page.title()}

    def back(self, params: dict) -> dict:
        page = self._ensure_page()
        page.go_back()
        return {"summary": f"Went back to {page.url}.", "url": page.url}

    def forward(self, params: dict) -> dict:
        page = self._ensure_page()
        page.go_forward()
        return {"summary": f"Went forward to {page.url}.", "url": page.url}

    # -- interaction ------------------------------------------------------
    def click(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("click requires a 'selector' parameter.")
        self._ensure_page().click(selector, button=params.get("button", "left"))
        return {"summary": f"Clicked {selector!r}.", "selector": selector}

    def hover(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("hover requires a 'selector' parameter.")
        self._ensure_page().hover(selector)
        return {"summary": f"Hovered over {selector!r}.", "selector": selector}

    def type_text(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("type requires a 'selector' parameter.")
        text = str(params.get("text", ""))
        page = self._ensure_page()
        if params.get("clear", True):
            page.fill(selector, text)
        else:
            page.type(selector, text)
        # The typed value is never echoed back.
        return {"summary": f"Typed {len(text)} character(s) into {selector!r}."}

    def press(self, params: dict) -> dict:
        key = params.get("key")
        if not key:
            raise ValueError("press requires a 'key' parameter.")
        page = self._ensure_page()
        selector = params.get("selector")
        if selector:
            page.press(selector, str(key))
            return {"summary": f"Pressed {key!r} in {selector!r}."}
        page.keyboard.press(str(key))
        return {"summary": f"Pressed {key!r}."}

    def select_option(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("select_option requires a 'selector' parameter.")
        kwargs = {k: params[k] for k in ("value", "label", "index") if k in params}
        if not kwargs:
            raise ValueError("select_option requires one of 'value', 'label' or 'index'.")
        self._ensure_page().select_option(selector, **kwargs)
        return {"summary": f"Selected an option in {selector!r}."}

    def check(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("check requires a 'selector' parameter.")
        checked = bool(params.get("checked", True))
        page = self._ensure_page()
        if checked:
            page.check(selector)
        else:
            page.uncheck(selector)
        return {"summary": f"{'Checked' if checked else 'Unchecked'} {selector!r}."}

    # -- reading ----------------------------------------------------------
    def current_url(self, params: dict) -> dict:
        page = self._ensure_page()
        return {
            "summary": f"Current URL: {page.url}",
            "url": page.url,
            "title": page.title(),
        }

    def get_text(self, params: dict) -> dict:
        selector = params.get("selector") or "body"
        max_chars = int(params.get("max_chars", 5000))
        text = self._ensure_page().inner_text(selector)
        truncated = len(text) > max_chars
        text = text[:max_chars]
        suffix = "\n...[truncated]" if truncated else ""
        return {
            "summary": f"Text of {selector!r}:\n{text}{suffix}",
            "text": text,
            "truncated": truncated,
        }

    def get_attribute(self, params: dict) -> dict:
        selector = params.get("selector")
        name = params.get("name")
        if not selector or not name:
            raise ValueError("get_attribute requires 'selector' and 'name'.")
        value = self._ensure_page().get_attribute(selector, str(name))
        return {
            "summary": f"{name} of {selector!r} = {value!r}",
            "value": value,
        }

    def count(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("count requires a 'selector' parameter.")
        total = self._ensure_page().locator(selector).count()
        return {"summary": f"Found {total} element(s) matching {selector!r}.", "count": int(total)}

    def exists(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("exists requires a 'selector' parameter.")
        present = self._ensure_page().locator(selector).count() > 0
        return {
            "summary": f"Element {selector!r} {'is' if present else 'is not'} present.",
            "exists": present,
        }

    def wait_for(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("wait_for requires a 'selector' parameter.")
        timeout = int(params.get("timeout", _DEFAULT_TIMEOUT_MS))
        state = params.get("state", "visible")
        self._ensure_page().wait_for_selector(selector, state=state, timeout=timeout)
        return {"summary": f"Element {selector!r} is {state}."}

    def find(self, params: dict) -> dict:
        selector = params.get("selector")
        if not selector:
            raise ValueError("find requires a 'selector' parameter.")
        limit = int(params.get("limit", 10))
        locator = self._ensure_page().locator(selector)
        total = locator.count()
        shown = min(total, max(0, limit))
        elements = [locator.nth(i).evaluate(_ELEMENT_JS) for i in range(shown)]
        return {
            "summary": f"Matched {total} element(s) for {selector!r}; showing {shown}.",
            "count": int(total),
            "elements": elements,
        }

    def inspect(self, params: dict) -> dict:
        page = self._ensure_page()
        limit = int(params.get("limit", 50))
        data = page.evaluate(_INSPECT_JS, limit) or {}
        summary = (
            f"Page {data.get('title')!r} ({data.get('url')}): "
            f"{len(data.get('links', []))} link(s), {len(data.get('forms', []))} form(s), "
            f"{len(data.get('headings', []))} heading(s)."
        )
        return {"summary": summary, **data}

    # -- forms ------------------------------------------------------------
    def fill_form(self, params: dict) -> dict:
        fields = params.get("fields")
        if not isinstance(fields, dict) or not fields:
            raise ValueError("fill_form requires a non-empty 'fields' object.")
        page = self._ensure_page()
        scope = params.get("selector")
        filled: list[str] = []
        for key, value in fields.items():
            selector = key if _looks_like_selector(key) else f'[name="{key}"], #{key}, [id="{key}"]'
            target = f"{scope} {selector}" if scope else selector
            page.fill(target, "" if value is None else str(value))
            filled.append(key)
        submitted = False
        if params.get("submit"):
            try:
                page.click('button[type="submit"], input[type="submit"], form button', timeout=5000)
            except Exception:  # noqa: BLE001 - fall back to pressing Enter
                page.keyboard.press("Enter")
            submitted = True
        return {
            "summary": f"Filled {len(filled)} field(s)"
            + (" and submitted the form." if submitted else "."),
            "filled": filled,
            "submitted": submitted,
        }

    def download(self, params: dict) -> dict:
        page = self._ensure_page()
        selector = params.get("selector")
        url = params.get("url")
        if not selector and not url:
            raise ValueError("download requires a 'selector' or a 'url'.")
        timeout = int(params.get("timeout", _DEFAULT_TIMEOUT_MS))
        with page.expect_download(timeout=timeout) as download_info:
            if selector:
                page.click(selector)
            else:
                page.goto(url)
        download = download_info.value
        suggested = download.suggested_filename or "download"
        target = _artifact_path(
            params.get("path") or f"outputs/artifacts/{suggested}"
        )
        download.save_as(str(target))
        return {
            "summary": f"Downloaded '{suggested}' to {target.name}.",
            "path": str(target),
            "filename": suggested,
        }

    # -- session ----------------------------------------------------------
    def tabs(self, params: dict) -> dict:
        context = self._ensure_context()
        op = params.get("op", "list")
        if op == "list":
            pages = context.pages
            return {
                "summary": f"{len(pages)} tab(s) open.",
                "count": len(pages),
                "tabs": [
                    {"index": i, "url": p.url, "title": p.title()}
                    for i, p in enumerate(pages)
                ],
            }
        if op == "open":
            page = context.new_page()
            page.set_default_timeout(_DEFAULT_TIMEOUT_MS)
            self._attach(page)
            self._page = page
            if params.get("url"):
                page.goto(params["url"])
            return {"summary": f"Opened a new tab at {page.url}.", "url": page.url}
        if op == "close":
            pages = context.pages
            if not pages:
                raise ValueError("There are no open tabs to close.")
            index = int(params.get("index", len(pages) - 1))
            if index < 0 or index >= len(pages):
                raise ValueError(f"Tab index {index} is out of range.")
            pages[index].close()
            remaining = context.pages
            self._page = remaining[-1] if remaining else None
            return {"summary": f"Closed tab {index}; {len(remaining)} remain(s).", "count": len(remaining)}
        if op == "switch":
            pages = context.pages
            index = int(params.get("index", 0))
            if index < 0 or index >= len(pages):
                raise ValueError(f"Tab index {index} is out of range.")
            self._page = pages[index]
            self._page.bring_to_front()
            return {"summary": f"Switched to tab {index} ({self._page.url}).", "url": self._page.url}
        raise ValueError(f"Unknown tabs op '{op}'. Allowed: list, open, close, switch.")

    def errors(self, params: dict) -> dict:
        limit = int(params.get("limit", _MAX_ERRORS))
        console = self._console[-limit:]
        page_errors = self._page_errors[-limit:]
        failed = self._failed_requests[-limit:]
        total = len(console) + len(page_errors) + len(failed)
        return {
            "summary": f"{total} console/page/network issue(s) captured.",
            "count": total,
            "console_errors": console,
            "page_errors": page_errors,
            "failed_requests": failed,
        }

    def session(self, params: dict) -> dict:
        context = self._ensure_context()
        page = self._page
        cookies = context.cookies()
        return {
            "summary": f"Session: {len(context.pages)} tab(s), {len(cookies)} cookie(s).",
            "tab_count": len(context.pages),
            "cookie_count": len(cookies),
            "url": page.url if page is not None else None,
            "title": page.title() if page is not None else None,
            "issue_count": len(self._console) + len(self._page_errors) + len(self._failed_requests),
        }

    # -- screenshots ------------------------------------------------------
    def screenshot(self, params: dict) -> dict:
        page = self._ensure_page()
        self._shot_count += 1
        name = params.get("path") or str(
            _ARTIFACT_DIR.relative_to(Path.cwd()) / f"browser-{self._shot_count:03d}.png"
        )
        target = _artifact_path(name)
        page.screenshot(path=str(target), full_page=bool(params.get("full_page", False)))
        return {"summary": f"Saved screenshot to {target.name}.", "path": str(target)}


_SESSION = BrowserSession()

_ACTIONS = {
    "launch": _SESSION.launch,
    "navigate": _SESSION.navigate,
    "reload": _SESSION.reload,
    "back": _SESSION.back,
    "forward": _SESSION.forward,
    "click": _SESSION.click,
    "hover": _SESSION.hover,
    "type": _SESSION.type_text,
    "press": _SESSION.press,
    "select_option": _SESSION.select_option,
    "check": _SESSION.check,
    "get_text": _SESSION.get_text,
    "get_attribute": _SESSION.get_attribute,
    "count": _SESSION.count,
    "exists": _SESSION.exists,
    "wait_for": _SESSION.wait_for,
    "screenshot": _SESSION.screenshot,
    "current_url": _SESSION.current_url,
    "inspect": _SESSION.inspect,
    "find": _SESSION.find,
    "fill_form": _SESSION.fill_form,
    "download": _SESSION.download,
    "tabs": _SESSION.tabs,
    "errors": _SESSION.errors,
    "session": _SESSION.session,
    "close": _SESSION.close,
}


def handle(action: str, params: dict) -> dict:
    handler = _ACTIONS.get(action)
    if handler is None:
        raise ValueError(f"Unknown browser action '{action}'. Allowed: {', '.join(_ACTIONS)}.")
    return handler(params)


if __name__ == "__main__":  # pragma: no cover - process entry point
    print("[browser_worker] ready", file=sys.stderr, flush=True)
    serve(handle)
