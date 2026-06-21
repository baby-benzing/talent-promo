"""Temporal activities for Resume Tailor Pro agent."""

import asyncio
import contextlib
import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path

from temporalio import activity
from temporalio.exceptions import ApplicationError

# Add apps/api to path to import config
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
APPS_API = PROJECT_ROOT / "apps" / "api"
if str(APPS_API) not in sys.path:
    sys.path.insert(0, str(APPS_API))

from apps.api.research_agents.deep_research import DeepResearchAgent
from config import get_settings

logger = logging.getLogger(__name__)


async def _heartbeat_loop(stop_event: asyncio.Event, interval_seconds: int = 20) -> None:
    """Continuously send heartbeats so long-running research isn't timed out."""
    try:
        while not stop_event.is_set():
            await asyncio.sleep(interval_seconds)
            activity.heartbeat("Resume Tailor Pro still running")
    except asyncio.CancelledError:
        raise


@dataclass
class DeepResearchActivityInput:
    """Input for Resume Tailor Pro activity.

    Supports researching:
    - Job posting URL (required)
    - Candidate LinkedIn profile (optional)
    - Company and job title for additional context
    """

    job_url: str
    linkedin_url: str = ""
    candidate_name: str = ""
    company_name: str = ""
    job_title: str = ""
    research_depth: str = "deep"
    source_resume: str = ""


@dataclass
class DeepResearchActivityOutput:
    """Output from Resume Tailor Pro activity."""

    final_report: str
    report_sections: list[dict]
    total_queries_used: int
    research_findings_count: int
    # Sub-agent research outputs
    candidate_research: dict | None
    job_company_research: dict | None
    similar_hire_research: dict | None
    # Tailored resume variants: [{label, summary, text}]
    resume_drafts: list[dict] = field(default_factory=list)


@activity.defn
async def run_deep_research_activity(input_data: DeepResearchActivityInput) -> DeepResearchActivityOutput:
    """Temporal activity that runs the Resume Tailor Pro agent.

    This activity wraps the LangGraph agent and executes it within the Temporal
    context, providing proper timeout handling, retries, and observability.

    The agent coordinates three sub-agents:
    - candidate_profile_researcher: Researches LinkedIn profiles using Exa
    - job_and_company_researcher: Researches job/company using Exa + Tavily
    - similar_hire_researcher: Researches recent hires using Exa

    Args:
        input_data: Research parameters including job URL and optional LinkedIn URL

    Returns:
        Research results with final report and sub-agent outputs
    """
    logger.info(f"Starting Resume Tailor Pro for: {input_data.job_title} at {input_data.company_name}")

    # Send heartbeat to indicate activity is alive
    activity.heartbeat("Initializing Resume Tailor Pro")

    try:
        # Get settings from centralized config
        settings = get_settings()

        # Validate required settings. Missing configuration is deterministic: retrying it in
        # the same worker environment cannot succeed, so raise non-retryable.
        if not settings.openai_api_key:
            raise ApplicationError("OPENAI_API_KEY not configured", non_retryable=True)
        if not settings.exa_api_key:
            raise ApplicationError(
                "EXA_API_KEY not configured - required for LinkedIn research",
                non_retryable=True,
            )
        if not settings.tavily_api_key:
            raise ApplicationError(
                "TAVILY_API_KEY not configured - required for deep research",
                non_retryable=True,
            )

        # Create agent using factory method (pulls config from settings)
        agent = DeepResearchAgent.from_settings(settings)

        # Override research_depth if specified
        if input_data.research_depth != "deep":
            agent.config.research_depth = input_data.research_depth  # type: ignore

        # Send heartbeat
        activity.heartbeat("Agent created, dispatching sub-agents")

        # Execute research (agent coordinates all sub-agents internally)
        stop_event = asyncio.Event()
        heartbeat_task = asyncio.create_task(_heartbeat_loop(stop_event))
        try:
            result = await agent.research(
                job_url=input_data.job_url,
                linkedin_url=input_data.linkedin_url,
                candidate_name=input_data.candidate_name,
                company_name=input_data.company_name,
                job_title=input_data.job_title,
                source_resume=input_data.source_resume,
            )
        finally:
            stop_event.set()
            heartbeat_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat_task

        # Send heartbeat
        activity.heartbeat("Research complete, preparing output")

        # Convert to activity output format. Read defensively: a graph run that produced no
        # final report is a deterministic failure (don't retry it), and missing optional keys
        # should default rather than raise a retryable KeyError.
        final_report = result.get("final_report")
        if not final_report:
            raise ApplicationError(
                "Research completed but produced no final report",
                non_retryable=True,
            )

        output = DeepResearchActivityOutput(
            final_report=final_report,
            report_sections=result.get("report_sections", []),
            resume_drafts=result.get("resume_drafts", []),
            total_queries_used=result.get("total_queries_used", 0),
            research_findings_count=result.get("research_findings_count", 0),
            candidate_research=result.get("candidate_research"),
            job_company_research=result.get("job_company_research"),
            similar_hire_research=result.get("similar_hire_research"),
        )

        logger.info(
            f"Resume Tailor Pro completed. "
            f"Queries: {output.total_queries_used}, "
            f"Findings: {output.research_findings_count}"
        )

        return output

    except asyncio.CancelledError:
        logger.warning("Resume Tailor Pro activity cancelled")
        raise
    except Exception as e:
        logger.error(f"Resume Tailor Pro activity failed: {str(e)}", exc_info=True)
        raise
