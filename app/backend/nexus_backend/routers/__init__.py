"""API router aggregation.

All feature routers are registered here so the main application only needs to
include a single ``api_router``. Future phases (agent, skills, media, ...) add
their routers to this file.
"""

from __future__ import annotations

from fastapi import APIRouter

from ..health import router as health_router
from .agent import router as agent_router
from .automation import router as automation_router
from .autonomy import router as autonomy_router
from .backup import router as backup_router
from .chat import router as chat_router
from .documents import router as documents_router
from .files import router as files_router
from .images import router as images_router
from .media import router as media_router
from .memory import router as memory_router
from .permissions import router as permissions_router
from .providers import router as providers_router
from .skills import router as skills_router
from .tools import router as tools_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(providers_router)
api_router.include_router(chat_router)
api_router.include_router(agent_router)
api_router.include_router(skills_router)
api_router.include_router(permissions_router)
api_router.include_router(tools_router)
api_router.include_router(media_router)
api_router.include_router(images_router)
api_router.include_router(automation_router)
api_router.include_router(documents_router)
api_router.include_router(memory_router)
api_router.include_router(files_router)
api_router.include_router(backup_router)
api_router.include_router(autonomy_router)
