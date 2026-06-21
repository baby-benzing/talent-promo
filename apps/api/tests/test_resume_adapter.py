"""Tests for the resume adapter and the UI-shaped /deep-result endpoint."""

import os
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

# Add project root to Python path to import the temporal module
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Ensure config can load before importing the app
os.environ.setdefault("OPENAI_API_KEY", "sk-test-key-12345")

from temporal.workflows.deep_research_workflow import (  # type: ignore # noqa: E402
    DeepResearchResult,
    DeepResearchWorkflowResult,
    ResumeDraft,
)

from main import app  # noqa: E402
from resume_adapter import build_resume_versions  # noqa: E402

client = TestClient(app)


class TestResumeAdapter:
    """The pure mapping from deep-research output -> UI version list."""

    def test_with_drafts(self):
        drafts = [
            {"label": "Balanced", "summary": "s1", "text": "RESUME A"},
            {"label": "Impact", "summary": "s2", "text": "RESUME B"},
        ]
        out = build_resume_versions("ORIGINAL", drafts)

        assert [v["id"] for v in out["versions"]] == ["original", "v1", "v2"]
        assert out["versions"][0]["text"] == "ORIGINAL"
        assert out["versions"][1]["label"] == "Balanced"
        assert out["drafts"] == {"original": "ORIGINAL", "v1": "RESUME A", "v2": "RESUME B"}

    def test_empty_still_has_original(self):
        out = build_resume_versions("", [])
        assert [v["id"] for v in out["versions"]] == ["original"]
        assert out["drafts"] == {"original": ""}

    def test_accepts_pydantic_models(self):
        out = build_resume_versions("orig", [ResumeDraft(label="L", summary="S", text="T")])
        assert out["versions"][1] == {"id": "v1", "label": "L", "summary": "S", "text": "T"}


def _completed_result() -> DeepResearchWorkflowResult:
    return DeepResearchWorkflowResult(
        job_url="https://example.com/job",
        company_name="Acme",
        job_title="SWE",
        source_resume="MY ORIGINAL RESUME",
        result=DeepResearchResult(
            final_report="report",
            report_sections=[],
            resume_drafts=[ResumeDraft(label="Balanced", summary="s", text="TAILORED RESUME")],
            total_queries_used=3,
            research_findings_count=0,
        ),
    )


class TestDeepResultEndpoint:
    """GET /deep-result returns the UI-shaped versions/drafts."""

    def test_completed_returns_versions(self):
        with patch("routers.research_agent.get_deep_temporal_client") as mock_get:
            mock_client = AsyncMock()
            mock_get.return_value = mock_client
            handle = AsyncMock()
            desc = MagicMock()
            desc.status.name = "COMPLETED"
            handle.describe = AsyncMock(return_value=desc)
            handle.result = AsyncMock(return_value=_completed_result())
            mock_client.get_workflow_handle = MagicMock(return_value=handle)

            resp = client.get("/api/research-agent/deep-result/deep-research-abc")

            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "completed"
            assert [v["id"] for v in data["versions"]] == ["original", "v1"]
            assert data["versions"][0]["text"] == "MY ORIGINAL RESUME"
            assert data["versions"][1]["text"] == "TAILORED RESUME"
            assert data["drafts"]["v1"] == "TAILORED RESUME"

    def test_running_returns_running(self):
        with patch("routers.research_agent.get_deep_temporal_client") as mock_get:
            mock_client = AsyncMock()
            mock_get.return_value = mock_client
            handle = AsyncMock()
            desc = MagicMock()
            desc.status.name = "RUNNING"
            handle.describe = AsyncMock(return_value=desc)
            mock_client.get_workflow_handle = MagicMock(return_value=handle)

            resp = client.get("/api/research-agent/deep-result/deep-research-abc")

            assert resp.status_code == 200
            assert resp.json()["status"] == "running"

    def test_failed_status_returns_failed(self):
        with patch("routers.research_agent.get_deep_temporal_client") as mock_get:
            mock_client = AsyncMock()
            mock_get.return_value = mock_client
            handle = AsyncMock()
            desc = MagicMock()
            desc.status.name = "FAILED"
            handle.describe = AsyncMock(return_value=desc)
            mock_client.get_workflow_handle = MagicMock(return_value=handle)

            resp = client.get("/api/research-agent/deep-result/deep-research-x")

            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "failed"
            assert "FAILED" in (data["error"] or "")

    def test_not_found_returns_404(self):
        with patch("routers.research_agent.get_deep_temporal_client") as mock_get:
            mock_client = AsyncMock()
            mock_get.return_value = mock_client
            # get_workflow_handle is synchronous — use MagicMock (not the auto AsyncMock).
            mock_client.get_workflow_handle = MagicMock(side_effect=Exception("nope"))

            resp = client.get("/api/research-agent/deep-result/nonexistent")

            assert resp.status_code == 404
