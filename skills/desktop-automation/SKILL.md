---
name: desktop-automation
description: Drive the Windows desktop with PyAutoGUI — move and click the mouse, drag, type and press keys, scroll, launch applications, find windows and take screenshots. Every action is classified and logged, and mutating steps require approval.
version: 1.0.0
author: Nexus
tags: [desktop, automation, pyautogui, windows, mouse, keyboard, screenshot, launch]
requires_tools:
  [
    automation_status,
    desktop_control,
    desktop_screen,
  ]
# The desktop engine is PyAutoGUI on Windows.
python_dependencies: [PyAutoGUI, pygetwindow]
permissions:
  tools:
    [
      automation_status,
      desktop_control,
      desktop_screen,
    ]
  filesystem: workspace
  network: false
examples:
  - "Show me the screen size and the current mouse position"
  - "Open Notepad and type a short note"
  - "Take a screenshot of my screen and save it under the workspace"
  - "List the open windows and activate the one titled 'Settings'"
  - "Click at (400, 300), then drag to (800, 300)"
---

# Desktop Automation

Use this skill for any task that drives the Windows desktop: moving and clicking
the mouse, dragging, typing and pressing keys, scrolling, launching applications,
finding and activating windows, and taking screenshots. All work runs through the
Phase 8 automation studio, which talks to a long-lived PyAutoGUI worker owned by
the tool runtime.

The tools group the desktop action vocabulary by concern:

- `desktop_control` — `move`, `click`, `double_click`, `right_click`,
  `mouse_down`, `mouse_up`, `drag`, `type`, `press`, `hotkey`, `scroll`,
  `launch_app`, `windows`;
- `desktop_screen` — `position`, `size`, `screenshot`;
- `automation_status` — diagnostics and the redacted action log.

## Steps

1. `automation_status` to confirm the desktop worker is available.
2. `desktop_screen` with `action: "size"` to learn the screen bounds and
   `action: "position"` to read the current pointer location. Take a
   `screenshot` first when you need to see the current state before acting.
3. Move and click with `desktop_control`: `move`, `click`, `double_click`,
   `right_click`, or `drag` (pass `x1, y1, x2, y2`). Use `mouse_down`/`mouse_up`
   for a manual press-hold sequence.
4. Type and send keys with `desktop_control`: `type` for text, `press` for a
   single key, `hotkey` for a chord (e.g. `["ctrl", "s"]`), and `scroll` to move
   the view.
5. Launch and manage applications: `launch_app` to start a program (give a path
   or command plus optional `args`), and `windows` to `list`, `find` or
   `activate` an open window by title.
6. Capture the result with `desktop_screen` `action: "screenshot"`, then read the
   trail with `automation_status` and report each completed action.

## Rules

- Mouse, keyboard and application actions act on the user's behalf and are HIGH
  risk; they are held for approval. Explain what you will click or type before
  doing it, and never drive the desktop while the user may be working without
  telling them.
- `launch_app` runs a local executable; only launch programs the user asked for
  and never pass credentials on the command line.
- Never attempt to defeat CAPTCHAs or bypass authentication, and never read,
  type or export credentials. Those actions are refused outright by the safety
  layer.
- Prefer `screenshot` to confirm state before a sequence of clicks, and prefer
  coordinates the user or a screenshot can justify over guesses.
- Keep paths workspace-relative; a path that escapes the workspace is rejected.
