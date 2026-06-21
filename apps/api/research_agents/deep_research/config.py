"""Configuration for Resume Tailor Pro agent.

Uses specialized models for different workflow stages:
- Research model: For sub-agent research and synthesis
- Report model: For final report generation
"""

from typing import Literal


class DeepResearchConfig:
    """Configuration for Resume Tailor Pro agent.

    Coordinates three sub-agents:
    - candidate_profile_researcher: Uses Exa for LinkedIn research
    - job_and_company_researcher: Uses Exa + Tavily for comprehensive research
    - similar_hire_researcher: Uses Exa for LinkedIn profile research
    """

    def __init__(
        self,
        openai_api_key: str,
        exa_api_key: str,
        tavily_api_key: str,
        # Model configuration
        research_model: str = "gpt-4o",
        final_report_model: str = "gpt-4o-mini",
        # Model parameters
        temperature: float = 0.1,
        reasoning_effort: str = "high",
        # Research limits
        max_queries: int = 25,
        max_searches_per_task: int = 7,
        max_iterations: int = 3,
        research_depth: Literal["fast", "deep"] = "deep",
        # Per-call resilience
        request_timeout: float = 45.0,
        max_retries: int = 2,
        # Resume generation
        num_resume_variants: int = 3,
    ):
        """Initialize configuration.

        Args:
            openai_api_key: OpenAI API key
            exa_api_key: Exa.ai API key for LinkedIn and web search
            tavily_api_key: Tavily API key for deep web search
            research_model: Model for research and synthesis (default: gpt-4o)
            final_report_model: Model for final report generation (default: gpt-4o-mini)
            temperature: Model temperature for non-reasoning models (default: 0.1)
            reasoning_effort: For o1/o3 models - minimal, low, medium, high (default: high)
            max_queries: Maximum total search queries (default: 25)
            max_searches_per_task: Maximum searches per sub-agent (default: 7)
            max_iterations: Maximum reflection iterations (default: 3)
            research_depth: Research depth mode (default: deep)
        """
        self.openai_api_key = openai_api_key
        self.exa_api_key = exa_api_key
        self.tavily_api_key = tavily_api_key

        # Model configuration
        self.research_model = research_model
        self.final_report_model = final_report_model

        # Backwards compatibility
        self.model_name = research_model
        self.summarization_model = final_report_model
        self.compression_model = final_report_model

        # Model parameters
        self.temperature = temperature
        self.reasoning_effort = reasoning_effort

        # Research limits
        self.max_queries = max_queries
        self.max_searches_per_task = max_searches_per_task
        self.max_iterations = max_iterations
        self.research_depth = research_depth

        # Per-call resilience: bound LLM tail latency so a single hung call fails fast
        # instead of stalling the serial chain (and tripping the Temporal heartbeat).
        self.request_timeout = request_timeout
        self.max_retries = max_retries

        # Number of tailored resume variants the resume_drafter produces (v1..vN).
        self.num_resume_variants = num_resume_variants

    def get_model_params(self, model_name: str) -> dict:
        """Get appropriate parameters for the model.

        O1/O3 models use reasoning_effort, other models use temperature.

        Args:
            model_name: Name of the model

        Returns:
            Dict of model parameters
        """
        # Check for reasoning models (o1, o3)
        if model_name.startswith("o1") or model_name.startswith("o3"):
            return {"reasoning_effort": self.reasoning_effort}
        else:
            return {"temperature": self.temperature}
