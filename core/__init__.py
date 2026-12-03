"""Nexus core domain package.

Contains provider-agnostic domain logic (LLM engine, and later: agent,
planner, executor, tools, permissions, memory). The FastAPI backend in
``app/backend`` is a thin API layer over this package.
"""
