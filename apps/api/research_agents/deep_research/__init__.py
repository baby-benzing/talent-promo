"""Resume Tailor Pro - Hierarchical research agent with sub-agents.

This agent coordinates three specialized sub-agents:
- candidate_profile_researcher: Researches LinkedIn profiles using Exa
- job_and_company_researcher: Researches job/company using Exa + Tavily
- similar_hire_researcher: Researches recent hires using Exa

Tools:
- Exa LinkedIn Search: Search LinkedIn profiles
- Exa Web Search: General web search
- Read URL Content: Fetch and parse URL content
- Tavily Search: Deep web search with AI summaries

The agent is framework-agnostic and can be used by:
- Temporal workflows (as activities)
- Direct API calls
- Other orchestration systems
"""

from apps.api.research_agents.deep_research.agent import DeepResearchAgent
from apps.api.research_agents.deep_research.config import DeepResearchConfig
from apps.api.research_agents.deep_research.state import (
    CandidateProfileResearch,
    JobAndCompanyResearch,
    ResearchState,
    SimilarHireResearch,
)

__all__ = [
    "DeepResearchAgent",
    "DeepResearchConfig",
    "ResearchState",
    "CandidateProfileResearch",
    "JobAndCompanyResearch",
    "SimilarHireResearch",
]
