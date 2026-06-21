"""LangGraph workflow for Resume Tailor Pro with hierarchical sub-agents.

Architecture:
- Orchestrator: Coordinates the three sub-agents
- candidate_profile_researcher: Researches candidate LinkedIn profile
- job_and_company_researcher: Researches job posting and company
- similar_hire_researcher: Researches recent hires
- Synthesis: Combines all research into recommendations
- Report: Generates final tailored resume report
"""

import logging

from apps.api.research_agents.deep_research.config import DeepResearchConfig
from apps.api.research_agents.deep_research.nodes import create_research_nodes
from apps.api.research_agents.deep_research.state import ResearchState, create_initial_state
from apps.api.research_agents.deep_research.tools import create_research_tools
from langchain_openai import ChatOpenAI
from langgraph.graph import END, StateGraph

logger = logging.getLogger(__name__)


def create_research_graph(config: DeepResearchConfig):
    """Create the LangGraph workflow for Resume Tailor Pro.

    Architecture:
    - Orchestrator coordinates three sub-agents
    - Each sub-agent conducts specialized research
    - Synthesis combines findings
    - Report generates final output

    Args:
        config: Configuration for the research agent

    Returns:
        Compiled LangGraph workflow
    """
    logger.info("Creating Resume Tailor Pro graph with sub-agents")

    # Initialize models
    research_model = ChatOpenAI(
        model=config.research_model,
        api_key=config.openai_api_key,
        timeout=config.request_timeout,
        max_retries=config.max_retries,
        **config.get_model_params(config.research_model),
    )

    report_model = ChatOpenAI(
        model=config.final_report_model,
        api_key=config.openai_api_key,
        timeout=config.request_timeout,
        max_retries=config.max_retries,
        **config.get_model_params(config.final_report_model),
    )

    logger.info(f"Models configured: research={config.research_model}, " f"report={config.final_report_model}")

    # Create tools
    tools = create_research_tools(exa_api_key=config.exa_api_key, tavily_api_key=config.tavily_api_key, max_results=5)

    # Create nodes
    nodes = create_research_nodes(
        research_model=research_model,
        report_model=report_model,
        tools=tools,
        max_queries=config.max_queries,
        max_searches_per_agent=config.max_searches_per_task,
        num_resume_variants=config.num_resume_variants,
    )

    # Build the graph
    workflow = StateGraph(ResearchState)

    # Add nodes. parallel_research runs the (1-3) independent sub-agents concurrently,
    # replacing the old orchestrator star-loop that ran them one at a time.
    workflow.add_node("parallel_research", nodes.parallel_research_node)
    workflow.add_node("synthesis", nodes.synthesis_node)
    workflow.add_node("report", nodes.report_generation_node)
    workflow.add_node("resume_drafter", nodes.resume_drafter_node)

    # Linear pipeline: research (parallel) -> synthesis -> report -> resume drafting -> END
    workflow.set_entry_point("parallel_research")
    workflow.add_edge("parallel_research", "synthesis")
    workflow.add_edge("synthesis", "report")
    workflow.add_edge("report", "resume_drafter")
    workflow.add_edge("resume_drafter", END)

    # Compile the graph
    app = workflow.compile()

    logger.info("Resume Tailor Pro graph created successfully")

    return app


async def run_research(
    config: DeepResearchConfig,
    job_url: str,
    linkedin_url: str = "",
    candidate_name: str = "",
    company_name: str = "",
    job_title: str = "",
    source_resume: str = "",
) -> ResearchState:
    """Run the Resume Tailor Pro workflow.

    Args:
        config: Configuration for the research agent
        job_url: URL of the job posting
        linkedin_url: Candidate's LinkedIn profile URL
        candidate_name: Candidate's name
        company_name: Name of the company (optional)
        job_title: Job title (optional)

    Returns:
        Final research state with completed report
    """
    logger.info(f"Starting Resume Tailor Pro for: {job_title} at {company_name}")

    # Create graph
    app = create_research_graph(config)

    # Create initial state
    initial_state = create_initial_state(
        job_url=job_url,
        linkedin_url=linkedin_url,
        candidate_name=candidate_name,
        company_name=company_name,
        job_title=job_title,
        source_resume=source_resume,
    )

    # Run the workflow
    final_state = await app.ainvoke(initial_state)

    logger.info(
        f"Research complete. Queries used: {final_state['total_queries_used']}, "
        f"Sections: {len(final_state['report_sections'])}"
    )

    return final_state
