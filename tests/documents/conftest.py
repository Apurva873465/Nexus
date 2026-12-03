"""Shared fixtures for the document studio tests (Phase 9).

The document libraries (python-docx, openpyxl, python-pptx, ReportLab, pypdf)
are installed, so these fixtures assume they are available — the same way the
image studio tests assume Pillow. The status tests report availability
explicitly, so a missing library surfaces as a failing assertion rather than a
collection error.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.documents import DocumentEngine, DocumentStudio
from core.documents.templates import list_templates
from core.execution.runtime import ToolRuntime
from core.tools.base import ToolContext


@pytest.fixture
def engine(tmp_path: Path) -> DocumentEngine:
    outputs = tmp_path / "outputs" / "documents"
    outputs.mkdir(parents=True, exist_ok=True)
    return DocumentEngine(outputs_dir=outputs, templates=list_templates())


@pytest.fixture
def studio(tmp_path: Path) -> DocumentStudio:
    return DocumentStudio.create(tmp_path)


@pytest.fixture
def document_context(tmp_path: Path, studio: DocumentStudio) -> ToolContext:
    runtime = ToolRuntime(documents=studio)
    return ToolContext(
        workspace_root=tmp_path, run_id="document-test", metadata={"runtime": runtime}
    )
