"""Router for research agent using Temporal workflows."""

import logging
import sys
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from temporalio.client import Client
from temporalio.contrib.openai_agents import OpenAIAgentsPlugin

# Add project root to Python path to import temporal module
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from temporal.workflows.deep_research_workflow import (  # type: ignore # noqa: E402
    DeepResearchRequest as WorkflowDeepResearchRequest,
)
from temporal.workflows.deep_research_workflow import (  # type: ignore # noqa: E402
    DeepResearchResult,
    DeepResearchWorkflow,
    DeepResearchWorkflowResult,
)
from temporal.workflows.research_workflow import (  # type: ignore # noqa: E402
    ResearchRequest as WorkflowResearchRequest,
)
from temporal.workflows.research_workflow import (  # type: ignore # noqa: E402
    ResearchResult,
    ResearchWorkflow,
    ResearchWorkflowResult,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/research-agent", tags=["research-agent"])

# Global Temporal client (initialized on startup)
_temporal_client: Client | None = None


async def get_temporal_client() -> Client:
    """Get or create Temporal client with OpenAI Agents plugin."""
    global _temporal_client
    if _temporal_client is None:
        import os

        from config import get_settings

        # Ensure OpenAI API key is available in environment for the plugin
        settings = get_settings()
        os.environ["OPENAI_API_KEY"] = settings.openai_api_key
        if settings.openai_model:
            os.environ["OPENAI_MODEL"] = settings.openai_model

        plugin = OpenAIAgentsPlugin()
        _temporal_client = await Client.connect(
            settings.temporal_address,
            namespace=settings.temporal_namespace,
            plugins=[plugin],
        )
    return _temporal_client


# Separate cached client for the deep-research endpoints, which deliberately run WITHOUT the
# OpenAI Agents plugin. Reused across /deep-analyze and /deep-status so we don't open a fresh
# gRPC connection on every start and every status poll (~180 polls per run), which added
# latency and could surface a live workflow as a spurious 404.
_deep_temporal_client: Client | None = None


async def get_deep_temporal_client() -> Client:
    """Get or create the cached Temporal client for deep-research endpoints (no plugin)."""
    global _deep_temporal_client
    if _deep_temporal_client is None:
        from temporalio.contrib.pydantic import pydantic_data_converter

        from config import get_settings

        settings = get_settings()
        _deep_temporal_client = await Client.connect(
            settings.temporal_address,
            namespace=settings.temporal_namespace,
            # Match the worker's converter (pydantic models in/out) and silence the warning.
            data_converter=pydantic_data_converter,
        )
    return _deep_temporal_client


class ResearchRequest(BaseModel):
    """Request for research agent."""

    job_title: str = Field(
        ...,
        description="The job title or role name to research",
        min_length=1,
        max_length=50,
    )
    job_url: str | None = Field(
        None,
        description="URL to the job posting (optional)",
        max_length=1000,
    )


class ResearchResponse(BaseModel):
    """Response with workflow ID for tracking."""

    request_id: str
    workflow_id: str
    job_title: str
    job_url: str | None
    status: str


class ResearchStatusResponse(BaseModel):
    """Response with workflow status and results if complete."""

    request_id: str
    workflow_id: str
    job_title: str
    job_url: str | None = None
    status: str
    result: ResearchResult | None = None
    usage: dict[str, int] | None = None
    error: str | None = None


class DeepResearchRequest(BaseModel):
    """Request for Resume Tailor Pro agent."""

    job_url: str = Field(
        ...,
        description="URL to the job posting",
        min_length=1,
        max_length=1000,
    )
    linkedin_url: str = Field(
        default="",
        description="Candidate's LinkedIn profile URL (optional)",
        max_length=1000,
    )
    candidate_name: str = Field(
        default="",
        description="Candidate's name (optional)",
        max_length=100,
    )
    company_name: str = Field(
        default="",
        description="Name of the company (optional)",
        max_length=100,
    )
    job_title: str = Field(
        default="",
        description="Job title (optional)",
        max_length=100,
    )
    research_depth: str = Field(
        default="deep",
        description="Research depth: 'fast' or 'deep'",
    )
    source_resume: str = Field(
        default="",
        description="The candidate's current resume text to tailor",
        max_length=50000,
    )


class DeepResearchResponse(BaseModel):
    """Response with Resume Tailor Pro workflow ID for tracking."""

    request_id: str
    workflow_id: str
    job_url: str
    linkedin_url: str = ""
    candidate_name: str = ""
    company_name: str
    job_title: str
    status: str


class DeepResearchStatusResponse(BaseModel):
    """Response with deep research workflow status and results if complete."""

    request_id: str
    workflow_id: str
    job_url: str
    company_name: str
    job_title: str
    status: str
    result: DeepResearchResult | None = None
    error: str | None = None


class ResumeVersion(BaseModel):
    """A resume version for the diff-review UI (original or a tailored variant)."""

    id: str
    label: str
    summary: str
    text: str


class DeepResultResponse(BaseModel):
    """UI-shaped result: resume versions ready for the diff-review screen."""

    workflow_id: str
    status: str  # "running" | "completed" | "failed"
    stage: str | None = None
    versions: list[ResumeVersion] = Field(default_factory=list)
    drafts: dict[str, str] = Field(default_factory=dict)
    error: str | None = None


@router.post("/analyze", response_model=ResearchResponse)
async def analyze_role(request: ResearchRequest) -> ResearchResponse:
    """
    Start research workflow using Temporal.

    This endpoint starts a durable Temporal workflow that:
    - Executes the OpenAI agent in a fault-tolerant manner
    - Provides automatic retries on failures
    - Enables progress tracking via Temporal UI
    - Returns immediately with a workflow ID for tracking

    The actual agent execution happens asynchronously in Temporal workers.
    Use the /status/{workflow_id} endpoint to check progress and results.
    """
    request_id = str(uuid.uuid4())
    workflow_id = f"research-{request_id}"

    logger.info(
        f"[{request_id}] Starting research workflow: {request.job_title}"
        + (f" ({request.job_url})" if request.job_url else "")
    )

    try:
        from config import get_settings

        # Get Temporal client
        client = await get_temporal_client()

        # Start workflow (non-blocking). Use the same settings-driven task queue the worker
        # listens on, so a TEMPORAL_TASK_QUEUE override can't strand the workflow.
        workflow_request = WorkflowResearchRequest(job_title=request.job_title, job_url=request.job_url)
        await client.start_workflow(
            ResearchWorkflow.run,
            workflow_request,
            id=workflow_id,
            task_queue=get_settings().temporal_task_queue,
        )

        logger.info(f"[{request_id}] Workflow started: {workflow_id}")

        return ResearchResponse(
            request_id=request_id,
            workflow_id=workflow_id,
            job_title=request.job_title,
            job_url=request.job_url,
            status="running",
        )

    except Exception as e:
        logger.error(f"[{request_id}] Failed to start workflow: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start research workflow: {str(e)}")


@router.get("/status/{workflow_id}", response_model=ResearchStatusResponse)
async def get_workflow_status(workflow_id: str) -> ResearchStatusResponse:
    """
    Get the status and results of a research workflow.

    Returns:
    - status: "running", "completed", or "failed"
    - result: Research results if completed
    - usage: Token usage if completed
    - error: Error message if failed
    """
    # Extract request_id from workflow_id
    request_id = workflow_id.replace("research-", "")

    try:
        # Get Temporal client
        client = await get_temporal_client()

        # Get workflow handle. result_type is required: an untyped handle deserializes the
        # workflow result to a plain dict, breaking attribute access on the model.
        handle = client.get_workflow_handle(workflow_id, result_type=ResearchWorkflowResult)

        # Check workflow status without blocking
        description = await handle.describe()
        status_name = description.status.name if description.status else "UNKNOWN"

        if status_name == "COMPLETED":
            # Workflow completed - fetch the result
            try:
                result = await handle.result()
                logger.info(f"[{request_id}] Workflow completed successfully")

                return ResearchStatusResponse(
                    request_id=request_id,
                    workflow_id=workflow_id,
                    job_title=result.job_title,
                    job_url=result.job_url,
                    status="completed",
                    result=result.result,
                    usage=result.usage,
                )
            except Exception as e:
                # Result fetch failed, but workflow says completed
                logger.error(f"[{request_id}] Failed to fetch completed workflow result: {str(e)}")
                return ResearchStatusResponse(
                    request_id=request_id,
                    workflow_id=workflow_id,
                    job_title="[Completed]",
                    job_url=None,
                    status="completed",
                    error=f"Failed to retrieve result: {str(e)}",
                )

        elif status_name == "RUNNING":
            # Workflow is still running - return immediately
            return ResearchStatusResponse(
                request_id=request_id,
                workflow_id=workflow_id,
                job_title="[In Progress]",
                job_url=None,
                status="running",
            )

        else:
            # Workflow failed or in another state
            return ResearchStatusResponse(
                request_id=request_id,
                workflow_id=workflow_id,
                job_title="[Failed]",
                job_url=None,
                status="failed",
                error=f"Workflow status: {status_name}",
            )

    except Exception as e:
        logger.error(f"[{request_id}] Failed to get workflow status: {str(e)}")
        raise HTTPException(status_code=404, detail=f"Workflow not found or error: {str(e)}")


@router.post("/deep-analyze", response_model=DeepResearchResponse)
async def deep_analyze_role(request: DeepResearchRequest) -> DeepResearchResponse:
    """
    Start Resume Tailor Pro workflow using Temporal and LangGraph.

    This endpoint starts a comprehensive research workflow that:
    - Uses hierarchical multi-agent architecture with LangGraph
    - Coordinates three specialized sub-agents:
      - candidate_profile_researcher: Researches LinkedIn profiles using Exa
      - job_and_company_researcher: Researches job/company using Exa + Tavily
      - similar_hire_researcher: Researches recent hires using Exa
    - Provides automatic retries on failures
    - Enables progress tracking via Temporal UI
    - Returns immediately with a workflow ID for tracking

    The workflow typically takes 5-10 minutes to complete.
    Use the /deep-status/{workflow_id} endpoint to check progress and results.
    """
    request_id = str(uuid.uuid4())
    workflow_id = f"deep-research-{request_id}"

    logger.info(f"[{request_id}] Starting Resume Tailor Pro workflow: {request.job_title} at {request.company_name}")

    try:
        from config import get_settings

        # Reuse the cached deep-research client (no OpenAI Agents plugin on this path).
        client = await get_deep_temporal_client()

        # Start workflow (non-blocking)
        workflow_request = WorkflowDeepResearchRequest(
            job_url=request.job_url,
            linkedin_url=request.linkedin_url,
            candidate_name=request.candidate_name,
            company_name=request.company_name,
            job_title=request.job_title,
            research_depth=request.research_depth,
            source_resume=request.source_resume,
        )
        # Same settings-driven task queue the worker listens on (avoids queue drift).
        await client.start_workflow(
            DeepResearchWorkflow.run,
            workflow_request,
            id=workflow_id,
            task_queue=get_settings().temporal_task_queue,
        )

        logger.info(f"[{request_id}] Resume Tailor Pro workflow started: {workflow_id}")

        return DeepResearchResponse(
            request_id=request_id,
            workflow_id=workflow_id,
            job_url=request.job_url,
            linkedin_url=request.linkedin_url,
            candidate_name=request.candidate_name,
            company_name=request.company_name,
            job_title=request.job_title,
            status="running",
        )

    except Exception as e:
        logger.error(f"[{request_id}] Failed to start deep research workflow: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to start deep research workflow: {str(e)}")


@router.get("/deep-status/{workflow_id}", response_model=DeepResearchStatusResponse)
async def get_deep_workflow_status(workflow_id: str) -> DeepResearchStatusResponse:
    """
    Get the status and results of a deep research workflow.

    Returns:
    - status: "running", "completed", or "failed"
    - result: Deep research results with full report if completed
    - error: Error message if failed
    """
    # Extract request_id from workflow_id
    request_id = workflow_id.replace("deep-research-", "")

    try:
        # Reuse the cached deep-research client (avoids a fresh connection per poll).
        client = await get_deep_temporal_client()

        # Get workflow handle (typed: an untyped handle yields a plain dict result).
        handle = client.get_workflow_handle(workflow_id, result_type=DeepResearchWorkflowResult)

        # Check workflow status without blocking
        description = await handle.describe()
        status_name = description.status.name if description.status else "UNKNOWN"

        if status_name == "COMPLETED":
            # Workflow completed - fetch the result
            try:
                result = await handle.result()
                logger.info(f"[{request_id}] Deep research workflow completed successfully")

                return DeepResearchStatusResponse(
                    request_id=request_id,
                    workflow_id=workflow_id,
                    job_url=result.job_url,
                    company_name=result.company_name,
                    job_title=result.job_title,
                    status="completed",
                    result=result.result,
                )
            except Exception as e:
                # Result fetch failed, but workflow says completed
                logger.error(f"[{request_id}] Failed to fetch completed workflow result: {str(e)}")
                return DeepResearchStatusResponse(
                    request_id=request_id,
                    workflow_id=workflow_id,
                    job_url="",
                    company_name="",
                    job_title="[Completed]",
                    status="completed",
                    error=f"Failed to retrieve result: {str(e)}",
                )

        elif status_name == "RUNNING":
            # Workflow is still running - return immediately
            return DeepResearchStatusResponse(
                request_id=request_id,
                workflow_id=workflow_id,
                job_url="",
                company_name="",
                job_title="[In Progress]",
                status="running",
            )

        else:
            # Workflow failed or in another state
            return DeepResearchStatusResponse(
                request_id=request_id,
                workflow_id=workflow_id,
                job_url="",
                company_name="",
                job_title="[Failed]",
                status="failed",
                error=f"Workflow status: {status_name}",
            )

    except Exception as e:
        logger.error(f"[{request_id}] Failed to get deep research workflow status: {str(e)}")
        raise HTTPException(status_code=404, detail=f"Workflow not found or error: {str(e)}")


@router.get("/deep-result/{workflow_id}", response_model=DeepResultResponse)
async def get_deep_result(workflow_id: str) -> DeepResultResponse:
    """UI-shaped result for the resume diff-review screen.

    Returns resume versions (original + tailored variants) and a draft-text map once the
    workflow completes; returns status="running" while in progress so the UI can poll, and
    status="failed" otherwise. This keeps /deep-status (raw research result) stable while
    giving the frontend a shape it can render directly.
    """
    from resume_adapter import build_resume_versions

    try:
        client = await get_deep_temporal_client()
        # Typed handle: without result_type, handle.result() returns a plain dict and
        # attribute access on the model fails (found by the live smoke test).
        handle = client.get_workflow_handle(workflow_id, result_type=DeepResearchWorkflowResult)
        description = await handle.describe()
        status_name = description.status.name if description.status else "UNKNOWN"

        if status_name == "COMPLETED":
            # Inner try: a completed-but-unmappable run is a 'failed' result, not a 404.
            try:
                result = await handle.result()
                mapped = build_resume_versions(result.source_resume, result.result.resume_drafts)
                return DeepResultResponse(
                    workflow_id=workflow_id,
                    status="completed",
                    stage="complete",
                    versions=[ResumeVersion(**v) for v in mapped["versions"]],
                    drafts=mapped["drafts"],
                )
            except Exception as e:
                logger.error(f"Failed to map completed deep result for {workflow_id}: {str(e)}")
                return DeepResultResponse(
                    workflow_id=workflow_id,
                    status="failed",
                    error=f"Result could not be read: {str(e)}",
                )
        elif status_name == "RUNNING":
            return DeepResultResponse(workflow_id=workflow_id, status="running", stage="running")
        else:
            return DeepResultResponse(
                workflow_id=workflow_id,
                status="failed",
                error=f"Workflow status: {status_name}",
            )

    except Exception as e:
        logger.error(f"Failed to get deep result for {workflow_id}: {str(e)}")
        raise HTTPException(status_code=404, detail=f"Workflow not found or error: {str(e)}")
