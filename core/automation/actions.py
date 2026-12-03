"""The canonical automation action vocabulary (Phase 8).

This module is the single source of truth for *which* browser and desktop
actions exist and which of them are sensitive. It is dependency-free (plain
tuples/sets) so both the tool layer and the worker processes can agree on it
without importing the whole automation package.

The worker processes keep their own dispatch tables; a test asserts that the
two stay in sync.
"""

from __future__ import annotations

# --- browser ---------------------------------------------------------------
BROWSER_ACTIONS: tuple[str, ...] = (
    "launch",
    "navigate",
    "reload",
    "back",
    "forward",
    "click",
    "hover",
    "type",
    "press",
    "select_option",
    "check",
    "get_text",
    "get_attribute",
    "count",
    "exists",
    "wait_for",
    "screenshot",
    "current_url",
    "inspect",
    "find",
    "fill_form",
    "download",
    "tabs",
    "errors",
    "session",
    "close",
)

# --- desktop ---------------------------------------------------------------
DESKTOP_ACTIONS: tuple[str, ...] = (
    "position",
    "size",
    "move",
    "click",
    "double_click",
    "right_click",
    "mouse_down",
    "mouse_up",
    "drag",
    "type",
    "press",
    "hotkey",
    "scroll",
    "screenshot",
    "launch_app",
    "windows",
)

# Actions that are *always* refused: Nexus does not defeat anti-bot/security
# controls and does not handle user credentials.
FORBIDDEN_ACTIONS: frozenset[str] = frozenset(
    {
        "solve_captcha",
        "bypass_captcha",
        "bypass_auth",
        "steal_credentials",
        "export_cookies",
        "read_passwords",
        "inject_credentials",
    }
)

# Human-readable labels for the actions that can act on the user's behalf.
BROWSER_SENSITIVE_LABELS: dict[str, str] = {
    "launch": "browser session management",
    "navigate": "web navigation",
    "click": "browser interaction",
    "type": "form input",
    "press": "keyboard input",
    "select_option": "form input",
    "check": "form input",
    "fill_form": "form submission",
    "download": "file download",
    "tabs": "browser session management",
}

DESKTOP_SENSITIVE_LABELS: dict[str, str] = {
    "move": "mouse control",
    "click": "mouse control",
    "double_click": "mouse control",
    "right_click": "mouse control",
    "mouse_down": "mouse control",
    "mouse_up": "mouse control",
    "drag": "mouse control",
    "type": "keyboard input",
    "press": "keyboard input",
    "hotkey": "keyboard input",
    "scroll": "mouse control",
    "screenshot": "screen capture",
    "launch_app": "application launch",
    "windows": "window control",
}
