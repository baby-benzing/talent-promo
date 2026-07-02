"""Resume Tailor Pro workflow using hierarchical sub-agents."""

import logging
from datetime import timedelta

from pydantic import BaseModel, Field
from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from temporal.activities.deep_research_activities import (
        DeepResearchActivityInput,
        DeepResearchActivityOutput,
        run_deep_research_activity,
    )

logger = logging.getLogger(__name__)


class DeepResearchRequest(BaseModel):
    """Input for Resume Tailor Pro workflow."""

    job_url: str = Field(..., description="URL of the job posting")
    linkedin_url: str = Field(default="", description="Candidate's LinkedIn profile URL")
    candidate_name: str = Field(default="", description="Candidate's name")
    company_name: str = Field(default="", description="Name of the company")
    job_title: str = Field(default="", description="Job title")
    research_depth: str = Field(default="deep", description="Research depth: 'fast' or 'deep'")
    source_resume: str = Field(default="", description="The candidate's current resume text to tailor")


class ReportSection(BaseModel):
    """A section of the research report."""

    title: str
    content: str
    key_points: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ResumeDraft(BaseModel):
    """A tailored resume variant produced by the resume_drafter."""

    label: str
    summary: str
    text: str


class DeepResearchResult(BaseModel):
    """Result from Resume Tailor Pro workflow."""

    final_report: str
    report_sections: list[ReportSection]
    resume_drafts: list[ResumeDraft] = Field(default_factory=list)
    total_queries_used: int
    research_findings_count: int
    # Sub-agent research outputs
    candidate_research: dict | None = None
    job_company_research: dict | None = None
    similar_hire_research: dict | None = None


class DeepResearchWorkflowResult(BaseModel):
    """Complete workflow result with metadata."""

    job_url: str
    linkedin_url: str = ""
    candidate_name: str = ""
    company_name: str
    job_title: str
    source_resume: str = ""
    result: DeepResearchResult


@workflow.defn
class DeepResearchWorkflow:
    """
    Temporal workflow for Resume Tailor Pro with hierarchical sub-agents.

    This workflow coordinates three specialized sub-agents:
    - candidate_profile_researcher: Researches LinkedIn profiles using Exa
    - job_and_company_researcher: Researches job/company using Exa + Tavily
    - similar_hire_researcher: Researches recent hires using Exa

    Provides:
    - Automatic retries on failures
    - Timeout handling with heartbeats
    - Progress tracking and observability
    - Distributed execution across workers
    """

    @workflow.run
    async def run(self, request: DeepResearchRequest) -> DeepResearchWorkflowResult:
        """
        Execute Resume Tailor Pro workflow.

        Args:
            request: Research request parameters including job URL and optional LinkedIn

        Returns:
            Complete research results with tailored recommendations
        """
        workflow.logger.info(f"Starting Resume Tailor Pro for: {request.job_title} at {request.company_name}")

        # Prepare activity input (API keys come from config, not passed here)
        activity_input = DeepResearchActivityInput(
            job_url=request.job_url,
            linkedin_url=request.linkedin_url,
            candidate_name=request.candidate_name,
            company_name=request.company_name,
            job_title=request.job_title,
            research_depth=request.research_depth,
            source_resume=request.source_resume,
        )

        # Execute research activity with proper timeout and retry policy
        # Research can take 5-10 minutes with multiple sub-agents
        activity_result = await workflow.execute_activity(
            run_deep_research_activity,
            activity_input,
            start_to_close_timeout=timedelta(minutes=15),
            heartbeat_timeout=timedelta(seconds=30),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=5),
                maximum_interval=timedelta(minutes=1),
                maximum_attempts=2,
                # Deterministic failures (bad input, missing config, validation, missing
                # result keys) must NOT be retried — retrying them only amplified a fast
                # failure into a multi-minute "bomb". The activity raises these as
                # non-retryable ApplicationError; the type names below are a safety net for
                # anything that surfaces as a plain exception.
                non_retryable_error_types=[
                    "ValueError",
                    "KeyError",
                    "TypeError",
                    "ValidationError",
                ],
            ),
        )

        # Convert activity output to workflow result
        report_sections = [
            ReportSection(
                title=section["title"],
                content=section["content"],
                key_points=section.get("key_points", []),
                sources=section.get("sources", []),
            )
            for section in activity_result.report_sections
        ]

        resume_drafts = [
            ResumeDraft(
                label=draft.get("label", ""),
                summary=draft.get("summary", ""),
                text=draft.get("text", ""),
            )
            for draft in activity_result.resume_drafts
        ]

        research_result = DeepResearchResult(
            final_report=activity_result.final_report,
            report_sections=report_sections,
            resume_drafts=resume_drafts,
            total_queries_used=activity_result.total_queries_used,
            research_findings_count=activity_result.research_findings_count,
            candidate_research=activity_result.candidate_research,
            job_company_research=activity_result.job_company_research,
            similar_hire_research=activity_result.similar_hire_research,
        )

        workflow.logger.info(
            f"Resume Tailor Pro completed - "
            f"Queries: {research_result.total_queries_used}, "
            f"Findings: {research_result.research_findings_count}, "
            f"Sections: {len(research_result.report_sections)}"
        )

        return DeepResearchWorkflowResult(
            job_url=request.job_url,
            linkedin_url=request.linkedin_url,
            candidate_name=request.candidate_name,
            company_name=request.company_name,
            job_title=request.job_title,
            source_resume=request.source_resume,
            result=research_result,
        )
