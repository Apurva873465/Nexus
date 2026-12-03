"""Nexus backend application entry point.

Creates the FastAPI application, wires up configuration, logging, the
workspace, the database and error handling, and manages startup/shutdown via
a lifespan handler.

Run locally:
    python -m uvicorn nexus_backend.main:app --app-dir app/backend --reload
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from core.agent.brain import Agent
from core.automation.studio import AutomationStudio
from core.autonomy.jobs import JobStore
from core.autonomy.remote import RemoteAccess
from core.autonomy.scheduler import ScheduleStore
from core.autonomy.studio import AutonomyStudio
from core.backup.manager import BackupManager
from core.execution.audit import AuditLog
from core.execution.engine import ExecutionEngine
from core.execution.limits import RunnerLimits
from core.execution.processes import ProcessKind, ProcessRegistry
from core.execution.runner import ToolRunner
from core.execution.runtime import ToolRuntime
from core.execution.workers import PersistentWorker
from core.executor.schemas import ExecutionLimits
from core.llm.manager import ProviderManager
from core.llm.registry import ProviderSettings, load_provider_settings
from core.documents.studio import DocumentStudio
from core.images.studio import ImageStudio
from core.media.studio import MediaStudio
from core.memory.studio import MemoryStudio
from core.permissions.approvals import ApprovalBroker
from core.permissions.manager import PermissionManager
from core.skills import SkillLoader
from core.tools import (
    AUTOMATION_TOOLS,
    AUTONOMY_TOOLS,
    DOCUMENT_TOOLS,
    IMAGE_TOOLS,
    MEDIA_TOOLS,
    MEMORY_TOOLS,
    build_registry,
)

from . import __version__
from .config_manager import Settings, get_settings
from .database import Database, SqliteApprovalHistory
from .errors import register_exception_handlers
from .logger import get_logger, setup_logging
from .routers import api_router
from .security import SecurityHeadersMiddleware
from .workspace import Workspace


def _build_provider_manager(settings: Settings, logger) -> ProviderManager:
    """Load provider config and apply environment overrides."""
    provider_settings: ProviderSettings = load_provider_settings(
        settings.provider_settings_path
    )

    if settings.nexus_default_provider:
        provider_settings.default_provider = settings.nexus_default_provider

    model_overrides = {
        "ollama": settings.ollama_default_model,
        "custom": settings.custom_default_model,
    }
    if settings.nexus_default_model and provider_settings.default_provider:
        model_overrides[provider_settings.default_provider] = settings.nexus_default_model

    for config in provider_settings.providers:
        override = model_overrides.get(config.id)
        if override:
            config.default_model = override

    return ProviderManager(
        provider_settings,
        api_keys=settings.provider_api_keys,
        base_url_overrides=settings.provider_base_urls,
        logger=logger.getChild("llm.manager"),
        config_path=settings.provider_settings_path,
        timeout=settings.nexus_llm_timeout,
        max_retries=settings.nexus_llm_max_retries,
    )


def _build_tool_registry(settings: Settings):
    """Assemble the agent's tool registry honouring the feature switches."""
    registry = build_registry()
    if not settings.nexus_exec_enabled:
        for name in ("run_command", "run_python", "list_processes", "kill_process"):
            registry.unregister(name)
    if not settings.nexus_automation_enabled:
        for tool_cls in AUTOMATION_TOOLS:
            registry.unregister(tool_cls.name)
    if not settings.nexus_media_enabled:
        for tool_cls in MEDIA_TOOLS:
            registry.unregister(tool_cls.name)
    if not settings.nexus_image_enabled:
        for tool_cls in IMAGE_TOOLS:
            registry.unregister(tool_cls.name)
    if not settings.nexus_document_enabled:
        for tool_cls in DOCUMENT_TOOLS:
            registry.unregister(tool_cls.name)
    if not settings.nexus_memory_enabled:
        for tool_cls in MEMORY_TOOLS:
            registry.unregister(tool_cls.name)
    if not settings.nexus_autonomy_enabled:
        for tool_cls in AUTONOMY_TOOLS:
            registry.unregister(tool_cls.name)
    return registry


def _build_runtime(settings: Settings, workspace: Workspace, logger) -> tuple[ToolRuntime, RunnerLimits]:
    """Build the execution runtime (engine, process registry, workers)."""
    limits = RunnerLimits(
        tool_timeout=settings.nexus_tool_timeout,
        command_timeout=settings.nexus_command_timeout,
        python_timeout=settings.nexus_python_timeout,
        browser_timeout=settings.nexus_browser_timeout,
        desktop_timeout=settings.nexus_desktop_timeout,
        max_output_bytes=settings.nexus_max_output_bytes,
        max_processes=settings.nexus_max_processes,
        approval_timeout=settings.nexus_permission_approval_timeout,
    )
    processes = ProcessRegistry()
    engine = ExecutionEngine(
        workspace_root=workspace.root,
        processes=processes,
        limits=limits,
        logger=logger.getChild("execution"),
    )
    browser = desktop = media = images = automation = documents = memory = None
    if settings.nexus_automation_enabled:
        browser = PersistentWorker(
            module="tools.workers.browser_worker",
            kind=ProcessKind.BROWSER,
            engine=engine,
            processes=processes,
            timeout=settings.nexus_browser_timeout,
            extra_env={
                "NEXUS_BROWSER_HEADLESS": "1" if settings.nexus_browser_headless else "0"
            },
            logger=logger.getChild("worker.browser"),
        )
        desktop = PersistentWorker(
            module="tools.workers.desktop_worker",
            kind=ProcessKind.DESKTOP,
            engine=engine,
            processes=processes,
            timeout=settings.nexus_desktop_timeout,
            logger=logger.getChild("worker.desktop"),
        )
        # Phase 8: the automation studio (safety layer + facades + action log)
        # wraps the two workers. Built once per process and shared by every
        # automation tool via context.metadata['runtime'].automation.
        automation = AutomationStudio.create(
            workspace.root,
            browser_worker=browser,
            desktop_worker=desktop,
            enabled=True,
            headless=settings.nexus_browser_headless,
            max_history=settings.nexus_automation_max_history,
            logger=logger.getChild("automation"),
        )
    # Phase 6: the media studio (FFmpeg client, editor, render jobs, TTS and
    # asset providers). Built once per process and shared by every media tool
    # via context.metadata['runtime'].media.
    if settings.nexus_media_enabled:
        media = MediaStudio.create(
            workspace.root,
            comfyui_url=settings.nexus_comfyui_url,
            default_tts_voice=settings.nexus_default_tts_voice,
            logger=logger.getChild("media"),
        )
    # Phase 7: the image studio (Pillow engine, editor and generation providers).
    # Built once per process and shared by every image tool via
    # context.metadata['runtime'].images.
    if settings.nexus_image_enabled:
        images = ImageStudio.create(
            workspace.root,
            generation_url=settings.nexus_image_generation_url,
            default_provider=settings.nexus_image_default_provider,
            logger=logger.getChild("images"),
        )
    # Phase 9: the document studio (readers, writers, templates, conversion and
    # verification for PDF/DOCX/XLSX/PPTX/CSV/TXT/Markdown). Built once per
    # process and shared by every document tool via
    # context.metadata['runtime'].documents.
    if settings.nexus_document_enabled:
        documents = DocumentStudio.create(
            workspace.root,
            logger=logger.getChild("documents"),
        )
    # Phase 10: the memory studio (SQLite-backed persistent memory + relevance
    # retrieval). Built once per process and shared by every memory tool via
    # context.metadata['runtime'].memory.
    if settings.nexus_memory_enabled:
        memory = MemoryStudio.create(
            workspace.root,
            db_path=settings.memory_db_path,
            max_context=settings.nexus_memory_max_context,
            default_method=settings.nexus_memory_default_method,
            logger=logger.getChild("memory"),
        )
    runtime = ToolRuntime(
        engine=engine,
        processes=processes,
        browser=browser,
        desktop=desktop,
        media=media,
        images=images,
        automation=automation,
        documents=documents,
        memory=memory,
    )
    return runtime, limits


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup and shutdown handling."""
    settings: Settings = app.state.settings
    logger = app.state.logger

    logger.info("Nexus backend starting (env=%s, version=%s)", settings.nexus_env, __version__)

    for problem in settings.validate_environment():
        logger.warning("Configuration warning: %s", problem)

    created = app.state.workspace.ensure_structure()
    if created:
        logger.info("Created %d missing directory(ies)", len(created))

    app.state.database.initialize()
    logger.info("Database ready at %s", app.state.database.db_path)

    manager: ProviderManager = app.state.provider_manager
    logger.info(
        "LLM engine ready: %d provider(s), default='%s'",
        len(manager.list_provider_info()),
        manager.settings.default_provider,
    )

    agent: Agent = app.state.agent
    logger.info(
        "Agent ready: %d tool(s), %d skill(s), policy=%s",
        len(agent.registry.names()),
        len(agent.skill_registry),
        type(agent.policy).__name__,
    )
    logger.info("Permissions: %s", app.state.permissions.describe())

    media = getattr(app.state.runtime, "media", None)
    if media is not None:
        media_status = media.status()
        logger.info(
            "Media studio ready: ffmpeg=%s, %d export profile(s), %d capability(ies), tts=%s",
            "available" if media_status["available"] else "unavailable",
            len(media_status["profiles"]),
            len(media_status.get("capabilities", [])),
            media_status["tts"]["default"],
        )
    else:
        logger.info("Media studio disabled")

    images = getattr(app.state.runtime, "images", None)
    if images is not None:
        image_status = images.status()
        engine = image_status["engine"]
        logger.info(
            "Image studio ready: pillow=%s, opencv=%s, %d profile(s), %d capability(ies), provider=%s",
            engine["pillow"],
            engine["opencv"],
            len(image_status["profiles"]),
            len(image_status["capabilities"]),
            image_status["providers"]["default"],
        )
    else:
        logger.info("Image studio disabled")

    automation = getattr(app.state.runtime, "automation", None)
    if automation is not None:
        automation_status = automation.status()
        logger.info(
            "Automation studio ready: browser=%s (%d action(s)), desktop=%s (%d action(s)), %d action(s) blocked",
            "available" if automation_status["browser"]["available"] else "unavailable",
            len(automation_status["browser"]["actions"]),
            "available" if automation_status["desktop"]["available"] else "unavailable",
            len(automation_status["desktop"]["actions"]),
            len(automation_status["forbidden_actions"]),
        )
    else:
        logger.info("Automation studio disabled")

    documents = getattr(app.state.runtime, "documents", None)
    if documents is not None:
        document_status = documents.status()
        doc_engine = document_status["engine"]
        ready = [name for name, entry in doc_engine["libraries"].items() if entry["available"]]
        logger.info(
            "Document studio ready: %d format(s), %d template(s), libraries=%s",
            len(doc_engine["formats"]),
            len(doc_engine["templates"]),
            ", ".join(ready) or "none",
        )
    else:
        logger.info("Document studio disabled")

    memory = getattr(app.state.runtime, "memory", None)
    if memory is not None:
        memory_status = memory.status()
        counts = memory_status["engine"]["counts"]
        summary = ", ".join(f"{name}={count}" for name, count in counts.items())
        logger.info(
            "Memory studio ready: db=%s (%s), max_context=%d, method=%s",
            memory_status["db_path"],
            summary,
            memory_status["engine"]["max_context"],
            memory_status["engine"]["default_method"],
        )
    else:
        logger.info("Memory studio disabled")

    backups = getattr(app.state, "backups", None)
    if backups is not None and backups.enabled:
        backup_status = backups.status()
        logger.info(
            "Backups ready: dir=%s, %d archive(s), retention=%d",
            backup_status["backup_dir"],
            backup_status["count"],
            backup_status["max_archives"],
        )
    else:
        logger.info("Backups disabled")

    autonomy = getattr(app.state, "autonomy", None)
    if autonomy is not None:
        await autonomy.start()
        autonomy_status = autonomy.status()
        logger.info(
            "Autonomy ready: %d specialist(s), %d workflow(s), %d schedule(s), "
            "scheduler=%s, plugins=%s, remote=%s",
            len(autonomy_status["specialists"]),
            len(autonomy_status["workflows"]),
            autonomy_status["schedules"],
            "running" if autonomy_status["scheduler_running"] else "stopped",
            "enabled" if settings.nexus_plugins_enabled else "disabled",
            "enabled" if autonomy_status["remote"]["enabled"] else "disabled",
        )
    else:
        logger.info("Autonomy disabled")

    logger.info("Startup complete - listening on %s:%s", settings.nexus_host, settings.nexus_port)
    try:
        yield
    finally:
        logger.info("Nexus backend shutting down")
        await app.state.runtime.shutdown()
        await app.state.provider_manager.aclose()
        app.state.database.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory. Accepts explicit settings for testing."""
    settings = settings or get_settings()
    logger = setup_logging(settings, force=True)
    workspace = Workspace(settings.nexus_root)
    database = Database(settings.db_path)
    provider_manager = _build_provider_manager(settings, logger)

    # Phase 5: the controlled execution pipeline. A single ToolRunner enforces
    # validation, permissions, approvals, time limits and auditing for every
    # tool call - from the agent and from the direct tools API alike.
    runtime, runner_limits = _build_runtime(settings, workspace, logger)
    approval_history = SqliteApprovalHistory(database)
    approvals = ApprovalBroker(
        timeout=settings.nexus_permission_approval_timeout,
        history=approval_history,
        logger=logger.getChild("permissions.approvals"),
    )
    permissions = PermissionManager(
        mode=settings.nexus_permission_mode,
        auto_approve_max=settings.nexus_permission_auto_approve_max,
        denied_tools=settings.permission_denied_tools,
        allowed_tools=settings.permission_allowed_tools,
        approvals=approvals,
    )
    audit = AuditLog(logger=logger.getChild("execution.audit"))
    registry = _build_tool_registry(settings)
    runner = ToolRunner(
        registry,
        permissions=permissions,
        runtime=runtime,
        limits=runner_limits,
        audit=audit,
        interactive=True,
        logger=logger.getChild("execution.runner"),
    )

    skill_loader = SkillLoader(workspace.root / "skills", logger=logger.getChild("skills"))
    skill_registry = skill_loader.discover() if settings.nexus_skills_enabled else None
    agent = Agent(
        provider_manager,
        workspace_root=workspace.root,
        registry=registry,
        permissions=permissions,
        runner=runner,
        runtime=runtime,
        audit=audit,
        limits=ExecutionLimits(
            max_steps=settings.nexus_agent_max_steps,
            max_tool_calls=settings.nexus_agent_max_tool_calls,
            timeout_seconds=settings.nexus_agent_timeout,
        ),
        logger=logger.getChild("agent"),
        skill_loader=skill_loader if settings.nexus_skills_enabled else None,
        skills=skill_registry,
        allow_skill_code=settings.nexus_skills_allow_code,
        max_skills=settings.nexus_skills_max,
        skill_min_score=settings.nexus_skills_min_score,
    )

    # Phase 13: the advanced autonomous-agent subsystem (multi-agent
    # coordination, reusable workflows, background jobs, the workflow
    # scheduler, the skill marketplace, optional plugins and remote access).
    # It is bound to the base agent and shared with the autonomy tools through
    # the runtime.
    autonomy: AutonomyStudio | None = None
    if settings.nexus_autonomy_enabled:
        autonomy = AutonomyStudio(
            agent,
            workspace_root=workspace.root,
            skills_dir=workspace.root / "skills",
            catalog_dir=settings.skill_catalog_dir,
            plugins_dir=settings.plugins_dir,
            jobs_store=JobStore(settings.jobs_path),
            schedules_store=ScheduleStore(settings.schedules_path),
            plugins_enabled=settings.nexus_plugins_enabled,
            remote=RemoteAccess(
                enabled=settings.nexus_remote_access_enabled,
                host=settings.nexus_remote_host,
                port=settings.nexus_remote_port,
                token=settings.nexus_remote_access_token,
            ),
            tick_seconds=settings.nexus_workflow_tick_seconds,
            logger=logger.getChild("autonomy"),
        )
        runtime.autonomy = autonomy

    # Phase 12: backup & restore over the durable state (databases + config).
    backups = BackupManager(
        workspace_root=workspace.root,
        backup_dir=settings.backup_dir,
        db_path=settings.db_path,
        memory_db_path=settings.memory_db_path,
        config_dir=workspace.config_dir,
        app_version=__version__,
        max_archives=settings.nexus_backup_max_archives,
        enabled=settings.nexus_backup_enabled,
        logger=logger.getChild("backup"),
    )

    app = FastAPI(
        title="Nexus Backend",
        description="Core API for the Nexus personal AI agent.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.logger = logger
    app.state.workspace = workspace
    app.state.database = database
    app.state.provider_manager = provider_manager
    app.state.agent = agent
    app.state.skill_loader = skill_loader
    app.state.runtime = runtime
    app.state.runner = runner
    app.state.permissions = permissions
    app.state.approval_history = approval_history
    app.state.audit = audit
    app.state.backups = backups
    app.state.autonomy = autonomy

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Phase 12: attach defensive HTTP security headers to every response.
    app.add_middleware(SecurityHeadersMiddleware)

    register_exception_handlers(app, logger)
    app.include_router(api_router, prefix=settings.nexus_api_prefix)

    @app.get("/", tags=["meta"])
    async def root() -> dict[str, str]:
        return {
            "app": settings.app_name,
            "version": __version__,
            "api": settings.nexus_api_prefix,
            "docs": "/docs",
        }

    if settings.is_development:
        # Development-only endpoint used to verify the error handler path.
        @app.get(f"{settings.nexus_api_prefix}/debug/boom", tags=["debug"])
        async def debug_boom() -> None:
            raise RuntimeError("Intentional error used to exercise error handling")

    logger.debug("Application created")
    return app


app = create_app()
