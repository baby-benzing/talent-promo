"""Resume Tailor Pro agent interface.

This module provides a simple interface for the Resume Tailor Pro agent,
which coordinates three specialized sub-agents to research and tailor
resume recommendations.

Sub-Agents:
- candidate_profile_researcher: Researches candidate's LinkedIn profile
- job_and_company_researcher: Researches job posting and company
- similar_hire_researcher: Researches recent hires at target company
"""

import logging
import os
from typing import TYPE_CHECKING, TypedDict

from apps.api.research_agents.deep_research.config import DeepResearchConfig
from apps.api.research_agents.deep_research.graph import run_research

if TYPE_CHECKING:
    from config import Settings

logger = logging.getLogger(__name__)


class ResearchOutput(TypedDict):
    """Clean output interface for the research agent."""

    final_report: str
    report_sections: list[dict]
    resume_drafts: list[dict]  # tailored resume variants: [{label, summary, text}]
    total_queries_used: int
    research_findings_count: int
    # Sub-agent outputs
    candidate_research: dict | None
    job_company_research: dict | None
    similar_hire_research: dict | None


class DeepResearchAgent:
    """Resume Tailor Pro agent - framework-agnostic wrapper.

    This agent coordinates three specialized sub-agents:
    - candidate_profile_researcher: Exa LinkedIn Search for candidate profiles
    - job_and_company_researcher: Exa + Tavily for job/company research
    - similar_hire_researcher: Exa LinkedIn Search for recent hires

    Can be used by any system (Temporal, direct calls, etc.)
    without exposing LangGraph implementation details.
    """

    def __init__(self, config: DeepResearchConfig):
        """Initialize agent with configuration.

        Args:
            config: Agent configuration including API keys and model settings
        """
        self.config = config
        logger.info(
            f"ResumeTailorPro initialized with models: "
            f"research={config.research_model}, report={config.final_report_model}"
        )

    async def research(
        self,
        job_url: str,
        linkedin_url: str = "",
        candidate_name: str = "",
        company_name: str = "",
        job_title: str = "",
        source_resume: str = "",
    ) -> ResearchOutput:
        """Execute research on a job posting and candidate profile.

        This is the main entry point for the agent. All LangGraph complexity
        is hidden behind this simple interface.

        Args:
            job_url: URL of the job posting to research
            linkedin_url: Candidate's LinkedIn profile URL (optional)
            candidate_name: Candidate's name (optional)
            company_name: Name of the company (optional)
            job_title: Job title (optional)

        Returns:
            ResearchOutput with final report and sub-agent research
        """
        logger.info(f"Starting research for: {job_title} at {company_name}")

        # Run the internal LangGraph workflow
        final_state = await run_research(
            config=self.config,
            job_url=job_url,
            linkedin_url=linkedin_url,
            candidate_name=candidate_name,
            company_name=company_name,
            job_title=job_title,
            source_resume=source_resume,
        )

        # Convert internal state to clean output format
        report_sections = []
        for section in final_state.get("report_sections", []):
            report_sections.append(
                {
                    "title": section.get("title", ""),
                    "content": section.get("content", ""),
                }
            )

        output = ResearchOutput(
            final_report=final_state.get("final_report", ""),
            report_sections=report_sections,
            resume_drafts=[dict(d) for d in final_state.get("resume_drafts", [])],
            total_queries_used=final_state.get("total_queries_used", 0),
            research_findings_count=len(final_state.get("report_sections", [])),
            candidate_research=dict(final_state.get("candidate_research"))
            if final_state.get("candidate_research")
            else None,
            job_company_research=dict(final_state.get("job_company_research"))
            if final_state.get("job_company_research")
            else None,
            similar_hire_research=dict(final_state.get("similar_hire_research"))
            if final_state.get("similar_hire_research")
            else None,
        )

        logger.info(
            f"Research complete - Queries: {output['total_queries_used']}, "
            f"Findings: {output['research_findings_count']}"
        )

        return output

    @classmethod
    def from_settings(cls, settings: "Settings") -> "DeepResearchAgent":
        """Create agent from centralized settings.

        This is the recommended way to create the agent in the application context,
        as it pulls configuration from the centralized config.py.

        Args:
            settings: Settings object from get_settings()

        Returns:
            Configured DeepResearchAgent instance

        Example:
            ```python
            from config import get_settings
            from apps.api.research_agents.deep_research import DeepResearchAgent

            settings = get_settings()
            agent = DeepResearchAgent.from_settings(settings)
            ```
        """
        config = DeepResearchConfig(
            openai_api_key=settings.openai_api_key,
            exa_api_key=settings.exa_api_key,
            tavily_api_key=settings.tavily_api_key,
            research_model=settings.deep_research_model,
            final_report_model=settings.deep_report_model,
            temperature=0.1,
            max_queries=settings.max_research_queries,
            max_iterations=settings.max_research_iterations,
            research_depth="deep",
        )
        return cls(config)

    @classmethod
    def from_env(cls) -> "DeepResearchAgent":
        """Create agent from environment variables.

        This method reads API keys directly from environment variables:
        - OPENAI_API_KEY
        - EXA_API_KEY
        - TAVILY_API_KEY

        Useful for standalone scripts or testing outside the application context.

        Returns:
            Configured DeepResearchAgent instance

        Raises:
            ValueError: If required environment variables are not set
        """
        openai_key = os.environ.get("OPENAI_API_KEY")
        exa_key = os.environ.get("EXA_API_KEY")
        tavily_key = os.environ.get("TAVILY_API_KEY")

        if not openai_key:
            raise ValueError("OPENAI_API_KEY environment variable not set")
        if not exa_key:
            raise ValueError("EXA_API_KEY environment variable not set")
        if not tavily_key:
            raise ValueError("TAVILY_API_KEY environment variable not set")

        config = DeepResearchConfig(
            openai_api_key=openai_key,
            exa_api_key=exa_key,
            tavily_api_key=tavily_key,
            max_queries=int(os.environ.get("MAX_RESEARCH_QUERIES", "25")),
            max_iterations=int(os.environ.get("MAX_RESEARCH_ITERATIONS", "3")),
        )
        return cls(config)
