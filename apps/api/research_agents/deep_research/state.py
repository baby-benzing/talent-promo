"""State management for Resume Tailor Pro agent with sub-agents.

Hierarchical agent structure:
- Main Agent (Resume Tailor Pro): Orchestrates research and generates tailored recommendations
- Sub-Agents:
  - candidate_profile_researcher: Researches candidate's LinkedIn profile
  - job_and_company_researcher: Researches job posting and company
  - similar_hire_researcher: Researches recent hires at target company
"""

from typing import Annotated, Literal, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph import add_messages


# Sub-agent research outputs
class CandidateProfileResearch(TypedDict):
    """Output from candidate_profile_researcher sub-agent."""

    name: str
    current_title: str
    current_company: str
    summary: str
    work_experience: list[str]
    skills: list[str]
    education: list[str]
    achievements: list[str]
    linkedin_url: str
    sources: list[str]
    raw_content: str


class JobAndCompanyResearch(TypedDict):
    """Output from job_and_company_researcher sub-agent."""

    job_title: str
    company_name: str
    summary: str
    job_requirements: list[str]
    job_responsibilities: list[str]
    required_skills: list[str]
    preferred_skills: list[str]
    company_overview: str
    company_culture: str
    recent_news: list[str]
    industry_context: str
    what_they_look_for: str
    sources: list[str]
    raw_content: str


class SimilarHireResearch(TypedDict):
    """Output from similar_hire_researcher sub-agent."""

    summary: str
    recent_hires: list[dict]  # List of {name, title, background, source}
    common_backgrounds: list[str]
    common_skills: list[str]
    hiring_patterns: str
    sources: list[str]
    raw_content: str


# Research state for tracking progress
class SubAgentTask(TypedDict):
    """A task assigned to a sub-agent."""

    agent_name: Literal["candidate_profile_researcher", "job_and_company_researcher", "similar_hire_researcher"]
    status: Literal["pending", "in_progress", "completed", "failed"]
    input_data: dict
    output_data: dict | None
    error: str | None


class ResearchState(TypedDict):
    """State for the Resume Tailor Pro agent workflow.

    Orchestrates research through three specialized sub-agents,
    then synthesizes results into tailored resume recommendations.
    """

    # Input parameters
    job_url: str
    linkedin_url: str
    candidate_name: str
    company_name: str
    job_title: str
    source_resume: str  # the candidate's current resume text, to be tailored

    # Agent coordination
    messages: Annotated[list[BaseMessage], add_messages]
    current_stage: Literal[
        "initializing",
        "researching_candidate",
        "researching_job",
        "researching_similar_hires",
        "synthesizing",
        "generating_recommendations",
        "drafting_resumes",
        "complete",
    ]

    # Sub-agent task tracking
    sub_agent_tasks: list[SubAgentTask]

    # Sub-agent research outputs
    candidate_research: CandidateProfileResearch | None
    job_company_research: JobAndCompanyResearch | None
    similar_hire_research: SimilarHireResearch | None

    # Synthesis and recommendations
    skill_alignment: dict  # {matched: [], gaps: [], transferable: []}
    positioning_strategy: str
    tailored_recommendations: list[str]

    # Final output
    final_report: str
    report_sections: list[dict]
    resume_drafts: list[dict]  # tailored resume variants: [{label, summary, text}]

    # Metrics
    total_queries_used: int
    research_findings_count: int


def create_initial_state(
    job_url: str,
    linkedin_url: str = "",
    candidate_name: str = "",
    company_name: str = "",
    job_title: str = "",
    source_resume: str = "",
) -> ResearchState:
    """Create initial state for Resume Tailor Pro workflow.

    Args:
        job_url: URL of the target job posting
        linkedin_url: Candidate's LinkedIn profile URL
        candidate_name: Candidate's name
        company_name: Target company name
        job_title: Target job title

    Returns:
        Initial research state
    """
    # Initialize sub-agent tasks
    sub_agent_tasks = []

    # Candidate profile research task (only if LinkedIn URL provided)
    if linkedin_url:
        sub_agent_tasks.append(
            SubAgentTask(
                agent_name="candidate_profile_researcher",
                status="pending",
                input_data={
                    "linkedin_url": linkedin_url,
                    "candidate_name": candidate_name,
                },
                output_data=None,
                error=None,
            )
        )

    # Job and company research task
    sub_agent_tasks.append(
        SubAgentTask(
            agent_name="job_and_company_researcher",
            status="pending",
            input_data={
                "job_url": job_url,
                "company_name": company_name,
                "job_title": job_title,
            },
            output_data=None,
            error=None,
        )
    )

    # Similar hire research task
    if company_name:
        sub_agent_tasks.append(
            SubAgentTask(
                agent_name="similar_hire_researcher",
                status="pending",
                input_data={
                    "company_name": company_name,
                    "job_title": job_title,
                },
                output_data=None,
                error=None,
            )
        )

    return ResearchState(
        # Input
        job_url=job_url,
        linkedin_url=linkedin_url,
        candidate_name=candidate_name,
        company_name=company_name,
        job_title=job_title,
        source_resume=source_resume,
        # Coordination
        messages=[],
        current_stage="initializing",
        sub_agent_tasks=sub_agent_tasks,
        # Research outputs
        candidate_research=None,
        job_company_research=None,
        similar_hire_research=None,
        # Synthesis
        skill_alignment={},
        positioning_strategy="",
        tailored_recommendations=[],
        # Final output
        final_report="",
        report_sections=[],
        resume_drafts=[],
        # Metrics
        total_queries_used=0,
        research_findings_count=0,
    )
