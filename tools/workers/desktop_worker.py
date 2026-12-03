"""Desktop automation worker (Phase 8).

A long-lived PyAutoGUI session driven over the JSON-line protocol. Started by
the execution engine as ``python -m tools.workers.desktop_worker``. The user's
mouse is only moved when an action explicitly asks for it, and PyAutoGUI's
failsafe (move the mouse to a screen corner to abort) is left enabled.

Phase 8 adds right-click, press/release, drag, application launching and
window detection on top of the Phase 5 action set.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .protocol import serve

_ARTIFACT_DIR = Path.cwd() / "outputs" / "artifacts"


def _artifact_path(name: str) -> Path:
    candidate = Path(name)
    if candidate.is_absolute():
        raise ValueError("Screenshot path must be workspace-relative.")
    target = (Path.cwd() / candidate).resolve()
    root = Path.cwd().resolve()
    if root not in target.parents and target != root:
        raise ValueError("Screenshot path escapes the workspace.")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


class DesktopSession:
    """Maps actions onto PyAutoGUI calls."""

    def __init__(self) -> None:
        self._gui = None
        self._shot_count = 0

    def _load(self):
        if self._gui is None:
            try:
                import pyautogui
            except ImportError as exc:  # pragma: no cover - dependency missing
                raise RuntimeError(
                    "PyAutoGUI is not installed; run 'pip install pyautogui'."
                ) from exc
            pyautogui.FAILSAFE = True
            pyautogui.PAUSE = 0.05
            self._gui = pyautogui
        return self._gui

    # -- actions ----------------------------------------------------------
    def position(self, params: dict) -> dict:
        x, y = self._load().position()
        return {"summary": f"Mouse is at ({x}, {y}).", "x": int(x), "y": int(y)}

    def size(self, params: dict) -> dict:
        width, height = self._load().size()
        return {"summary": f"Screen is {width}x{height}.", "width": int(width), "height": int(height)}

    def move(self, params: dict) -> dict:
        x, y = int(params["x"]), int(params["y"])
        self._load().moveTo(x, y, duration=float(params.get("duration", 0.2)))
        return {"summary": f"Moved mouse to ({x}, {y})."}

    def click(self, params: dict) -> dict:
        gui = self._load()
        x, y = params.get("x"), params.get("y")
        if x is not None and y is not None:
            gui.click(int(x), int(y))
        else:
            gui.click()
        return {"summary": "Performed a left click."}

    def double_click(self, params: dict) -> dict:
        gui = self._load()
        x, y = params.get("x"), params.get("y")
        if x is not None and y is not None:
            gui.doubleClick(int(x), int(y))
        else:
            gui.doubleClick()
        return {"summary": "Performed a double click."}

    def right_click(self, params: dict) -> dict:
        gui = self._load()
        x, y = params.get("x"), params.get("y")
        if x is not None and y is not None:
            gui.rightClick(int(x), int(y))
        else:
            gui.rightClick()
        return {"summary": "Performed a right click."}

    def mouse_down(self, params: dict) -> dict:
        gui = self._load()
        x, y = params.get("x"), params.get("y")
        if x is not None and y is not None:
            gui.moveTo(int(x), int(y))
        button = str(params.get("button", "left"))
        gui.mouseDown(button=button)
        return {"summary": f"Held the {button} mouse button down."}

    def mouse_up(self, params: dict) -> dict:
        button = str(params.get("button", "left"))
        self._load().mouseUp(button=button)
        return {"summary": f"Released the {button} mouse button."}

    def drag(self, params: dict) -> dict:
        try:
            x1, y1 = int(params["x1"]), int(params["y1"])
            x2, y2 = int(params["x2"]), int(params["y2"])
        except (KeyError, TypeError):
            raise ValueError("drag requires 'x1', 'y1', 'x2' and 'y2'.")
        gui = self._load()
        gui.moveTo(x1, y1)
        gui.dragTo(x2, y2, duration=float(params.get("duration", 0.3)),
                   button=str(params.get("button", "left")))
        return {"summary": f"Dragged from ({x1}, {y1}) to ({x2}, {y2})."}

    def type_text(self, params: dict) -> dict:
        text = str(params.get("text", ""))
        self._load().typewrite(text, interval=float(params.get("interval", 0.01)))
        return {"summary": f"Typed {len(text)} character(s)."}

    def press(self, params: dict) -> dict:
        key = params.get("key")
        if not key:
            raise ValueError("press requires a 'key' parameter.")
        self._load().press(str(key))
        return {"summary": f"Pressed {key!r}."}

    def hotkey(self, params: dict) -> dict:
        keys = params.get("keys")
        if not keys or not isinstance(keys, list):
            raise ValueError("hotkey requires a 'keys' list.")
        self._load().hotkey(*[str(k) for k in keys])
        return {"summary": f"Pressed hotkey {'+'.join(str(k) for k in keys)}."}

    def scroll(self, params: dict) -> dict:
        amount = int(params.get("amount", 100))
        self._load().scroll(amount)
        return {"summary": f"Scrolled {amount}."}

    def screenshot(self, params: dict) -> dict:
        gui = self._load()
        self._shot_count += 1
        name = params.get("path") or str(
            _ARTIFACT_DIR.relative_to(Path.cwd()) / f"desktop-{self._shot_count:03d}.png"
        )
        target = _artifact_path(name)
        gui.screenshot(str(target))
        return {"summary": f"Saved screenshot to {target.name}.", "path": str(target)}

    # -- applications & windows ------------------------------------------
    def launch_app(self, params: dict) -> dict:
        target = params.get("path") or params.get("command")
        if not target:
            raise ValueError("launch_app requires a 'path' or 'command'.")
        extra = params.get("args") or []
        if not isinstance(extra, list):
            raise ValueError("launch_app 'args' must be a list.")
        args = [str(target)] + [str(a) for a in extra]
        try:
            proc = subprocess.Popen(args)  # noqa: S603 - explicit user request
        except OSError as exc:
            raise ValueError(f"Could not launch {target!r}: {exc}") from exc
        return {"summary": f"Launched {target}.", "pid": proc.pid, "command": args}

    def windows(self, params: dict) -> dict:
        gui = self._load()
        op = params.get("op", "list")
        if op == "list":
            titles = [t for t in gui.getAllTitles() if t]
            return {
                "summary": f"{len(titles)} window(s) detected.",
                "count": len(titles),
                "titles": titles,
            }
        title = params.get("title")
        if op == "find":
            if not title:
                raise ValueError("windows find requires a 'title'.")
            matches = [w.title for w in gui.getWindowsWithTitle(str(title))]
            return {"summary": f"{len(matches)} window(s) matching {title!r}.", "titles": matches}
        if op == "activate":
            if not title:
                raise ValueError("windows activate requires a 'title'.")
            matches = gui.getWindowsWithTitle(str(title))
            if not matches:
                raise ValueError(f"No window matching {title!r}.")
            matches[0].activate()
            return {"summary": f"Activated window {matches[0].title!r}."}
        raise ValueError(f"Unknown windows op '{op}'. Allowed: list, find, activate.")


_SESSION = DesktopSession()

_ACTIONS = {
    "position": _SESSION.position,
    "size": _SESSION.size,
    "move": _SESSION.move,
    "click": _SESSION.click,
    "double_click": _SESSION.double_click,
    "right_click": _SESSION.right_click,
    "mouse_down": _SESSION.mouse_down,
    "mouse_up": _SESSION.mouse_up,
    "drag": _SESSION.drag,
    "type": _SESSION.type_text,
    "press": _SESSION.press,
    "hotkey": _SESSION.hotkey,
    "scroll": _SESSION.scroll,
    "screenshot": _SESSION.screenshot,
    "launch_app": _SESSION.launch_app,
    "windows": _SESSION.windows,
}


def handle(action: str, params: dict) -> dict:
    handler = _ACTIONS.get(action)
    if handler is None:
        raise ValueError(f"Unknown desktop action '{action}'. Allowed: {', '.join(_ACTIONS)}.")
    return handler(params)


if __name__ == "__main__":  # pragma: no cover - process entry point
    print("[desktop_worker] ready", file=sys.stderr, flush=True)
    serve(handle)
