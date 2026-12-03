"""Browser and desktop automation tools (Phase 8).

These tools drive a real browser (Playwright/Chromium) and the desktop
(PyAutoGUI) through the long-lived worker processes owned by the tool runtime.
Rather than talking to a worker directly, every call goes through the safety
facades in :mod:`core.automation` (reached via ``context.metadata['runtime']``),
which refuse forbidden actions, classify risk and record a redacted audit
trail.

The eight tools group the canonical action vocabulary
(:mod:`core.automation.actions`) by concern:

* :class:`AutomationStatusTool` - read-only diagnostics + action log;
* :class:`BrowserSessionTool`, :class:`BrowserNavigateTool`,
  :class:`BrowserInteractTool`, :class:`BrowserReadTool`,
  :class:`BrowserCaptureTool` - the browser surfaces;
* :class:`DesktopControlTool`, :class:`DesktopScreenTool` - the desktop
  surfaces.

Driving a browser or the mouse/keyboard can act on the user's behalf, so the
mutating tools are HIGH risk and are held for approval. Read-only tools stay
SAFE; each tool also refines its risk per action via :meth:`assess_risk`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..automation import (
    BROWSER_ACTIONS,
    DESKTOP_ACTIONS,
    classify_browser,
    classify_desktop,
)
from ..permissions.base import PermissionLevel
from ..permissions.risk import RiskAssessment
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..automation.studio import AutomationStudio
    from ..automation.facade import AutomationFacade

# --- action groups ---------------------------------------------------------
BROWSER_SESSION_ACTIONS = (
    "launch",
    "close",
    "reload",
    "back",
    "forward",
    "tabs",
    "session",
    "current_url",
)
BROWSER_NAVIGATE_ACTIONS = ("navigate", "wait_for")
BROWSER_INTERACT_ACTIONS = (
    "click",
    "hover",
    "type",
    "press",
    "select_option",
    "check",
    "fill_form",
)
BROWSER_READ_ACTIONS = (
    "get_text",
    "get_attribute",
    "count",
    "exists",
    "find",
    "inspect",
    "errors",
)
BROWSER_CAPTURE_ACTIONS = ("screenshot", "download")

DESKTOP_CONTROL_ACTIONS = (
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
    "launch_app",
    "windows",
)
DESKTOP_SCREEN_ACTIONS = ("position", "size", "screenshot")


def _action_parameters(actions: tuple[str, ...], *, examples: str) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": list(actions),
                "description": "Which action to perform.",
            },
            "params": {
                "type": "object",
                "description": f"Action parameters. {examples}",
            },
        },
        "required": ["action"],
        "additionalProperties": False,
    }


def _studio(context: ToolContext) -> "AutomationStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "automation", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The automation studio is not available for this run.")
    return studio


def _facade(context: ToolContext, kind: str) -> "AutomationFacade":
    studio = _studio(context)
    if not studio.enabled:
        raise ToolExecutionError("Automation is disabled on this Nexus install.")
    facade = studio.browser if kind == "browser" else studio.desktop
    if facade is None:
        raise ToolExecutionError(
            f"{kind.capitalize()} automation is not enabled on this Nexus install."
        )
    if not facade.available:
        raise ToolExecutionError(
            f"The {kind} worker is not running, so {kind} automation is unavailable."
        )
    return facade


class _AutomationTool(Tool):
    """Shared base for the automation tools."""

    category = "automation"
    _kind: str = ""
    _actions: tuple[str, ...] = ()
    _classifier = None  # set by subclasses

    def _validate(self, arguments: dict[str, Any]) -> str:
        action = arguments.get("action")
        if action not in self._actions:
            raise ToolValidationError(
                f"Unknown {self._kind} action '{action}'. "
                f"Allowed: {', '.join(self._actions)}."
            )
        return str(action)

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        action = str(arguments.get("action", ""))
        params = arguments.get("params") or {}
        risk = self._classifier(action, params)
        return RiskAssessment.at_risk(risk.reason) if risk.risky else RiskAssessment.safe()

    async def _dispatch(
        self, arguments: dict[str, Any], context: ToolContext
    ) -> ToolResult:
        action = self._validate(arguments)
        facade = _facade(context, self._kind)
        outcome = await facade.perform(action, dict(arguments.get("params") or {}))
        if not outcome.ok:
            raise ToolExecutionError(outcome.error or f"{self._kind} action '{action}' failed.")
        return ToolResult.success(outcome.summary, data=outcome.data)


# --------------------------------------------------------------------------
# diagnostics
# --------------------------------------------------------------------------
class AutomationStatusTool(_AutomationTool):
    name = "automation_status"
    description = (
        "Report browser/desktop automation availability, the action catalog and "
        "the recent (redacted) action log."
    )
    parameters = {
        "type": "object",
        "properties": {
            "history_limit": {
                "type": "integer",
                "description": "How many recent actions to return (default 20).",
            }
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        runtime = context.metadata.get("runtime")
        studio = getattr(runtime, "automation", None) if runtime is not None else None
        if studio is None:
            return ToolResult.success(
                "Automation is not enabled on this Nexus install.",
                data={"enabled": False},
            )
        status = studio.status()
        limit = int(arguments.get("history_limit", 20))
        history = studio.history(limit) if limit > 0 else []
        lines = [
            f"Automation: {'enabled' if status['enabled'] else 'disabled'} "
            f"(headless={status['headless']})",
            f"Browser: {'available' if status['browser']['available'] else 'unavailable'} "
            f"({len(status['browser']['actions'])} action(s))",
            f"Desktop: {'available' if status['desktop']['available'] else 'unavailable'} "
            f"({len(status['desktop']['actions'])} action(s))",
            f"Actions logged: {status['log']['total']} "
            f"({status['log']['failures']} failed, {status['log']['kept']} kept)",
        ]
        if history:
            lines.append("Recent actions:")
            lines.extend(
                f"  - {r['kind']}:{r['action']} "
                f"({'ok' if r['ok'] else 'failed'}) {r.get('summary') or r.get('error') or ''}".rstrip()
                for r in history
            )
        return ToolResult.success(
            "\n".join(lines),
            data={"enabled": True, **status, "history": history},
        )


# --------------------------------------------------------------------------
# browser
# --------------------------------------------------------------------------
class BrowserSessionTool(_AutomationTool):
    name = "browser_session"
    description = (
        "Manage a web browser session: launch/close the browser, reload, go "
        "back/forward, list/switch tabs and read the current session/URL."
    )
    parameters = _action_parameters(
        BROWSER_SESSION_ACTIONS,
        examples="e.g. {'tabs': {'op': 'list'}} or {'headless': true} for launch.",
    )
    permission_level = PermissionLevel.HIGH
    _kind = "browser"
    _actions = BROWSER_SESSION_ACTIONS
    _classifier = staticmethod(classify_browser)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


class BrowserNavigateTool(_AutomationTool):
    name = "browser_navigate"
    description = (
        "Navigate the browser to a URL and wait for elements. Requires approval."
    )
    parameters = _action_parameters(
        BROWSER_NAVIGATE_ACTIONS,
        examples="e.g. {'url': 'https://example.com'} for navigate.",
    )
    permission_level = PermissionLevel.HIGH
    _kind = "browser"
    _actions = BROWSER_NAVIGATE_ACTIONS
    _classifier = staticmethod(classify_browser)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


class BrowserInteractTool(_AutomationTool):
    name = "browser_interact"
    description = (
        "Interact with page elements: click, hover, type, press keys, select "
        "options, toggle checkboxes and fill forms. Requires approval."
    )
    parameters = _action_parameters(
        BROWSER_INTERACT_ACTIONS,
        examples=(
            "e.g. {'selector': '#submit'} for click, "
            "{'selector': '#email', 'text': 'a@b.com'} for type, "
            "{'fields': {'email': 'a@b.com'}, 'submit': true} for fill_form."
        ),
    )
    permission_level = PermissionLevel.HIGH
    _kind = "browser"
    _actions = BROWSER_INTERACT_ACTIONS
    _classifier = staticmethod(classify_browser)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


class BrowserReadTool(_AutomationTool):
    name = "browser_read"
    description = (
        "Read from the page: element text/attributes, counts, existence, element "
        "search, a full page inspection and captured console/network errors."
    )
    parameters = _action_parameters(
        BROWSER_READ_ACTIONS,
        examples=(
            "e.g. {'selector': 'h1'} for get_text, "
            "{'selector': 'a'} for find, {'limit': 50} for inspect."
        ),
    )
    permission_level = PermissionLevel.SAFE
    _kind = "browser"
    _actions = BROWSER_READ_ACTIONS
    _classifier = staticmethod(classify_browser)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


class BrowserCaptureTool(_AutomationTool):
    name = "browser_capture"
    description = "Capture a page screenshot or download a file (workspace-confined)."
    parameters = _action_parameters(
        BROWSER_CAPTURE_ACTIONS,
        examples="e.g. {'full_page': true} for screenshot, {'selector': '#dl'} for download.",
    )
    permission_level = PermissionLevel.MODERATE
    _kind = "browser"
    _actions = BROWSER_CAPTURE_ACTIONS
    _classifier = staticmethod(classify_browser)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


# --------------------------------------------------------------------------
# desktop
# --------------------------------------------------------------------------
class DesktopControlTool(_AutomationTool):
    name = "desktop_control"
    description = (
        "Control the desktop: move/click the mouse, drag, type, press keys, "
        "scroll, launch an application and manage windows. Requires approval."
    )
    parameters = _action_parameters(
        DESKTOP_CONTROL_ACTIONS,
        examples=(
            "e.g. {'x': 100, 'y': 200} for move, {'text': 'hello'} for type, "
            "{'keys': ['ctrl', 's']} for hotkey, {'path': 'notepad.exe'} for launch_app."
        ),
    )
    permission_level = PermissionLevel.HIGH
    _kind = "desktop"
    _actions = DESKTOP_CONTROL_ACTIONS
    _classifier = staticmethod(classify_desktop)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


class DesktopScreenTool(_AutomationTool):
    name = "desktop_screen"
    description = "Inspect the screen: mouse position, screen size and a screenshot."
    parameters = _action_parameters(
        DESKTOP_SCREEN_ACTIONS,
        examples="e.g. {} for position/size, {'path': 'outputs/artifacts/shot.png'} for screenshot.",
    )
    permission_level = PermissionLevel.MODERATE
    _kind = "desktop"
    _actions = DESKTOP_SCREEN_ACTIONS
    _classifier = staticmethod(classify_desktop)

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        return await self._dispatch(arguments, context)


AUTOMATION_TOOLS = (
    AutomationStatusTool,
    BrowserSessionTool,
    BrowserNavigateTool,
    BrowserInteractTool,
    BrowserReadTool,
    BrowserCaptureTool,
    DesktopControlTool,
    DesktopScreenTool,
)

# The canonical action vocabulary these tools must cover (kept in sync by a test).
_GROUND_TRUTH_BROWSER = BROWSER_ACTIONS
_GROUND_TRUTH_DESKTOP = DESKTOP_ACTIONS
