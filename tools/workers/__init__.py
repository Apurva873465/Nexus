"""Nexus tool worker scripts (Phase 5).

Long-lived automation workers (browser, desktop) live here. Each is launched
as ``python -m tools.workers.<name>`` by the execution engine and speaks the
newline-delimited JSON protocol implemented in :mod:`tools.workers.protocol`.
"""
