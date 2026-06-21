"""Agent nodes for Resume Tailor Pro workflow.

Implements:
- Main orchestrator node (Resume Tailor Pro)
- Sub-agent nodes:
  - candidate_profile_researcher
  - job_and_company_researcher
  - similar_hire_researcher
- Synthesis and report generation nodes
"""

import asyncio
import logging
from typing import Any, cast

from apps.api.research_agents.deep_research.prompts import (
    CANDIDATE_PROFILE_RESEARCHER_PROMPT,
    FINAL_REPORT_PROMPT,
    JOB_AND_COMPANY_RESEARCHER_PROMPT,
    RESUME_DRAFTER_PROMPT,
    RESUME_DRAFTER_SYSTEM_PROMPT,
    RESUME_TAILOR_PRO_SYSTEM_PROMPT,
    RESUME_TAILOR_SYNTHESIS_PROMPT,
    SIMILAR_HIRE_RESEARCHER_PROMPT,
    get_today_str,
)
from apps.api.research_agents.deep_research.state import (
    CandidateProfileResearch,
    JobAndCompanyResearch,
    ResearchState,
    SimilarHireResearch,
    SubAgentTask,
)
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class SkillAlignmentResult(BaseModel):
    """Structured skill alignment extracted during synthesis."""

    matched: list[str] = Field(default_factory=list, description="Candidate skills that directly match the job")
    gaps: list[str] = Field(default_factory=list, description="Required skills the candidate appears to lack")
    transferable: list[str] = Field(default_factory=list, description="Adjacent skills to position as relevant")


class SynthesisResult(BaseModel):
    """Structured output of the synthesis step (replaces brittle regex extraction)."""

    skill_alignment: SkillAlignmentResult = Field(default_factory=SkillAlignmentResult)
    positioning_strategy: str = Field(default="", description="2-4 sentence positioning strategy")
    tailored_recommendations: list[str] = Field(
        default_factory=list, description="Concrete, actionable resume-tailoring recommendations"
    )


# Tool allow-lists per sub-agent. Every name MUST exist in the tool registry built by
# create_research_tools() (see tools.py); kept in sync with the per-agent tool guidance in
# prompts.py. A stale name here previously left every sub-agent with an empty tool list, so the
# model emitted no tool calls and the pipeline silently produced empty research. The assertion in
# ResearchNodes.__init__ now fails loudly at construction if any of these drift out of sync.
CANDIDATE_PROFILE_TOOLS = [
    "exa_linkedin_discover",
    "exa_linkedin_preview",
    "exa_get_highlights",
    "exa_get_contents",
    "think_tool",
]
JOB_AND_COMPANY_TOOLS = [
    "exa_discover",
    "exa_get_highlights",
    "exa_get_contents",
    "tavily_deep_search",
    "think_tool",
]
SIMILAR_HIRE_TOOLS = [
    "exa_linkedin_discover",
    "exa_discover",
    "exa_linkedin_preview",
    "exa_get_contents",
    "think_tool",
]

# Distinct "angles" for the tailored resume variants the resume_drafter produces (v1..vN).
# Each angle re-emphasizes the SAME real experience differently; it never changes the facts.
RESUME_DRAFT_ANGLES = [
    {
        "label": "Balanced & ATS-optimized",
        "summary": "Even coverage with strong keyword alignment to the job description.",
        "instruction": (
            "Produce a well-rounded resume that maximizes ATS keyword alignment with the target "
            "role while keeping each section balanced. Lead with a concise professional summary."
        ),
    },
    {
        "label": "Impact & metrics-forward",
        "summary": "Leads with quantified outcomes and achievements.",
        "instruction": (
            "Emphasize measurable impact: surface quantified achievements and outcomes first in "
            "each role. Only use metrics that appear in or are directly supported by the source resume."
        ),
    },
    {
        "label": "Seniority & leadership-forward",
        "summary": "Highlights scope, ownership, and leadership signals.",
        "instruction": (
            "Emphasize scope, ownership, cross-functional leadership, and strategic impact suited "
            "to a more senior framing of the candidate's real experience."
        ),
    },
]


class ResearchNodes:
    """Collection of nodes for the Resume Tailor Pro workflow.

    Implements hierarchical agent architecture:
    - Main agent orchestrates sub-agents
    - Sub-agents conduct specialized research
    - Synthesis combines all findings into recommendations
    """

    def __init__(
        self,
        research_model: ChatOpenAI,
        report_model: ChatOpenAI,
        tools: list[Any],
        max_queries: int = 25,
        max_searches_per_agent: int = 7,
        num_resume_variants: int = 3,
    ):
        """Initialize research nodes.

        Args:
            research_model: Model for research and analysis
            report_model: Model for final report generation
            tools: List of research tools
            max_queries: Maximum total queries allowed
            max_searches_per_agent: Maximum searches per sub-agent
            num_resume_variants: Number of tailored resume variants to draft
        """
        self.research_model = research_model
        self.report_model = report_model
        self.tools = tools
        self.max_queries = max_queries
        self.max_searches_per_agent = max_searches_per_agent
        self.num_resume_variants = num_resume_variants

        # Tool lookup by name
        self.tool_registry = {getattr(tool, "name", f"tool_{idx}"): tool for idx, tool in enumerate(tools)}

        # Fail fast if any sub-agent references a tool that is not in the registry.
        self._validate_tool_lists()

        # Create model with tools bound for sub-agents
        self.research_model_with_tools = research_model.bind_tools(tools)

    def _validate_tool_lists(self) -> None:
        """Ensure every sub-agent tool allow-list resolves against the registry.

        Guards against the stale-tool-name class of bug where a renamed tool silently
        leaves a sub-agent with zero tools (see docs/deep-research-makeover.md).
        """
        required = set(CANDIDATE_PROFILE_TOOLS) | set(JOB_AND_COMPANY_TOOLS) | set(SIMILAR_HIRE_TOOLS)
        missing = sorted(name for name in required if name not in self.tool_registry)
        if missing:
            raise ValueError(
                f"Sub-agent tool allow-lists reference unknown tools: {missing}. "
                f"Available tools: {sorted(self.tool_registry)}"
            )

    # =========================================================================
    # SUB-AGENT: Candidate Profile Researcher
    # =========================================================================

    def candidate_profile_researcher_node(self, state: ResearchState) -> dict[str, Any]:
        """Research candidate's professional profile using LinkedIn."""
        logger.info("Candidate Profile Researcher starting")

        # Get task input
        task = next((t for t in state["sub_agent_tasks"] if t["agent_name"] == "candidate_profile_researcher"), None)

        if not task:
            return self._mark_task_failed(state, "candidate_profile_researcher", "No task found")

        linkedin_url = task["input_data"].get("linkedin_url", "")
        candidate_name = task["input_data"].get("candidate_name", "")

        if not linkedin_url:
            return self._mark_task_failed(state, "candidate_profile_researcher", "No LinkedIn URL provided")

        try:
            # Create research prompt
            prompt = CANDIDATE_PROFILE_RESEARCHER_PROMPT.format(
                date=get_today_str(),
                candidate_name=candidate_name,
                linkedin_url=linkedin_url,
            )

            # Execute research with tools
            result = self._execute_sub_agent_research(
                prompt=prompt,
                tools_to_use=CANDIDATE_PROFILE_TOOLS,
            )

            # Parse result into structured output
            research_output = CandidateProfileResearch(
                name=candidate_name,
                current_title="",  # Extracted from research
                current_company="",
                summary=result.get("summary", ""),
                work_experience=result.get("experiences", []),
                skills=result.get("skills", []),
                education=result.get("education", []),
                achievements=result.get("achievements", []),
                linkedin_url=linkedin_url,
                sources=result.get("sources", []),
                raw_content=result.get("raw_content", ""),
            )

            queries_used = result.get("queries_used", 0)

            return self._mark_task_completed(
                state,
                "candidate_profile_researcher",
                research_output,
                queries_used,
            )

        except Exception as e:
            logger.error(f"Candidate profile research failed: {e}")
            return self._mark_task_failed(state, "candidate_profile_researcher", str(e))

    # =========================================================================
    # SUB-AGENT: Job and Company Researcher
    # =========================================================================

    def job_and_company_researcher_node(self, state: ResearchState) -> dict[str, Any]:
        """Research job posting and company."""
        logger.info("Job and Company Researcher starting")

        # Get task input
        task = next((t for t in state["sub_agent_tasks"] if t["agent_name"] == "job_and_company_researcher"), None)

        if not task:
            return self._mark_task_failed(state, "job_and_company_researcher", "No task found")

        job_url = task["input_data"].get("job_url", state.get("job_url", ""))
        company_name = task["input_data"].get("company_name", state.get("company_name", ""))
        job_title = task["input_data"].get("job_title", state.get("job_title", ""))

        try:
            # Create research prompt
            prompt = JOB_AND_COMPANY_RESEARCHER_PROMPT.format(
                date=get_today_str(),
                job_url=job_url,
                company_name=company_name,
                job_title=job_title,
            )

            # Execute research with tools
            result = self._execute_sub_agent_research(
                prompt=prompt,
                tools_to_use=JOB_AND_COMPANY_TOOLS,
            )

            # Parse result into structured output
            research_output = JobAndCompanyResearch(
                job_title=job_title,
                company_name=company_name,
                job_requirements=result.get("requirements", []),
                job_responsibilities=result.get("responsibilities", []),
                required_skills=result.get("required_skills", []),
                preferred_skills=result.get("preferred_skills", []),
                company_overview=result.get("company_overview", ""),
                company_culture=result.get("company_culture", ""),
                recent_news=result.get("recent_news", []),
                industry_context=result.get("industry_context", ""),
                what_they_look_for=result.get("what_they_look_for", ""),
                sources=result.get("sources", []),
                raw_content=result.get("raw_content", ""),
            )

            queries_used = result.get("queries_used", 0)

            return self._mark_task_completed(
                state,
                "job_and_company_researcher",
                research_output,
                queries_used,
            )

        except Exception as e:
            logger.error(f"Job/company research failed: {e}")
            return self._mark_task_failed(state, "job_and_company_researcher", str(e))

    # =========================================================================
    # SUB-AGENT: Similar Hire Researcher
    # =========================================================================

    def similar_hire_researcher_node(self, state: ResearchState) -> dict[str, Any]:
        """Research recent hires at company in similar roles."""
        logger.info("Similar Hire Researcher starting")

        # Get task input
        task = next((t for t in state["sub_agent_tasks"] if t["agent_name"] == "similar_hire_researcher"), None)

        if not task:
            return self._mark_task_failed(state, "similar_hire_researcher", "No task found")

        company_name = task["input_data"].get("company_name", state.get("company_name", ""))
        job_title = task["input_data"].get("job_title", state.get("job_title", ""))

        if not company_name:
            return self._mark_task_failed(state, "similar_hire_researcher", "No company name provided")

        try:
            # Create research prompt
            prompt = SIMILAR_HIRE_RESEARCHER_PROMPT.format(
                date=get_today_str(),
                company_name=company_name,
                job_title=job_title,
            )

            # Execute research with tools
            result = self._execute_sub_agent_research(
                prompt=prompt,
                tools_to_use=SIMILAR_HIRE_TOOLS,
            )

            # Parse result into structured output
            research_output = SimilarHireResearch(
                recent_hires=result.get("recent_hires", []),
                common_backgrounds=result.get("common_backgrounds", []),
                common_skills=result.get("common_skills", []),
                hiring_patterns=result.get("hiring_patterns", ""),
                sources=result.get("sources", []),
                raw_content=result.get("raw_content", ""),
            )

            queries_used = result.get("queries_used", 0)

            return self._mark_task_completed(
                state,
                "similar_hire_researcher",
                research_output,
                queries_used,
            )

        except Exception as e:
            logger.error(f"Similar hire research failed: {e}")
            return self._mark_task_failed(state, "similar_hire_researcher", str(e))

    # =========================================================================
    # PARALLEL RESEARCH DISPATCH
    # =========================================================================

    async def parallel_research_node(self, state: ResearchState) -> dict[str, Any]:
        """Run all pending sub-agent researchers concurrently, then merge their results.

        Replaces the old orchestrator star-loop that serialized the three independent
        researchers. Each researcher node is blocking (LLM + web-search I/O), so we run
        them in threads via asyncio.gather to get true concurrency (~3x on the research
        phase, the dominant cost), then merge the per-agent partial state updates into one.
        """
        logger.info("Parallel research dispatch starting")

        method_map = {
            "candidate_profile_researcher": self.candidate_profile_researcher_node,
            "job_and_company_researcher": self.job_and_company_researcher_node,
            "similar_hire_researcher": self.similar_hire_researcher_node,
        }
        pending = [
            t
            for t in state["sub_agent_tasks"]
            if t["status"] in ("pending", "in_progress") and t["agent_name"] in method_map
        ]

        partials = await asyncio.gather(
            *(asyncio.to_thread(method_map[t["agent_name"]], state) for t in pending),
            return_exceptions=True,
        )

        base_queries = state.get("total_queries_used", 0)
        total_queries = base_queries
        research_outputs: dict[str, Any] = {}
        task_overrides: dict[str, SubAgentTask] = {}
        messages: list[Any] = []

        for partial in partials:
            if isinstance(partial, BaseException):
                logger.error(f"Sub-agent crashed: {partial}")
                continue
            # Each partial sums its own queries onto the shared base; recover the delta.
            total_queries += partial.get("total_queries_used", base_queries) - base_queries
            for key in ("candidate_research", "job_company_research", "similar_hire_research"):
                if key in partial:
                    research_outputs[key] = partial[key]
            for task in partial.get("sub_agent_tasks", []):
                if task["status"] in ("completed", "failed"):
                    task_overrides[task["agent_name"]] = task
            messages.extend(partial.get("messages", []))

        updated_tasks = [task_overrides.get(t["agent_name"], t) for t in state["sub_agent_tasks"]]

        return {
            **research_outputs,
            "sub_agent_tasks": updated_tasks,
            "total_queries_used": total_queries,
            "current_stage": "synthesizing",
            "messages": messages or [AIMessage(content="Research complete.")],
        }

    # =========================================================================
    # SYNTHESIS NODE
    # =========================================================================

    def synthesis_node(self, state: ResearchState) -> dict[str, Any]:
        """Synthesize all research findings into recommendations."""
        logger.info("Synthesis node starting")

        # Gather all research outputs
        candidate_research = state.get("candidate_research") or {}
        job_company_research = state.get("job_company_research") or {}
        similar_hire_research = state.get("similar_hire_research") or {}

        # Format research for synthesis
        candidate_summary = self._format_research_for_prompt(candidate_research)
        job_company_summary = self._format_research_for_prompt(job_company_research)
        similar_hire_summary = self._format_research_for_prompt(similar_hire_research)

        # Create synthesis prompt
        synthesis_prompt = RESUME_TAILOR_SYNTHESIS_PROMPT.format(
            candidate_research=candidate_summary,
            job_company_research=job_company_summary,
            similar_hire_research=similar_hire_summary,
        )

        messages = [
            SystemMessage(content=RESUME_TAILOR_PRO_SYSTEM_PROMPT.format(date=get_today_str())),
            HumanMessage(content=synthesis_prompt),
        ]

        try:
            # Forced-schema output: the model returns a typed SynthesisResult, so skill
            # alignment + recommendations are real structured data (not regex-scraped text).
            structured_model = self.research_model.with_structured_output(SynthesisResult)
            result = cast(SynthesisResult, structured_model.invoke(messages))

            return {
                "skill_alignment": result.skill_alignment.model_dump(),
                "positioning_strategy": result.positioning_strategy,
                "tailored_recommendations": result.tailored_recommendations,
                "current_stage": "generating_recommendations",
                "messages": [AIMessage(content="Synthesis complete. Generating final report.")],
            }

        except Exception as e:
            logger.error(f"Structured synthesis failed: {e}; falling back to plain synthesis")
            # Graceful fallback so the pipeline still produces drafts even if the model
            # can't satisfy the schema: capture the free-text positioning at least.
            try:
                response = self.research_model.invoke(messages)
                return {
                    "positioning_strategy": str(response.content),
                    "current_stage": "generating_recommendations",
                    "messages": [AIMessage(content="Synthesis complete (unstructured fallback).")],
                }
            except Exception as inner:
                logger.error(f"Synthesis fallback also failed: {inner}")
                return {
                    "current_stage": "generating_recommendations",
                    "messages": [AIMessage(content=f"Synthesis had issues: {inner}")],
                }

    # =========================================================================
    # REPORT GENERATION NODE
    # =========================================================================

    def report_generation_node(self, state: ResearchState) -> dict[str, Any]:
        """Generate final tailored resume report."""
        logger.info("Report generation starting")

        # Build research summary
        research_summary = self._build_research_summary(state)
        skill_alignment = state.get("skill_alignment", {})
        positioning_strategy = state.get("positioning_strategy", "")

        # Create final report prompt
        report_prompt = FINAL_REPORT_PROMPT.format(
            date=get_today_str(),
            research_summary=research_summary,
            skill_alignment=self._format_skill_alignment(skill_alignment),
            positioning_strategy=positioning_strategy,
        )

        try:
            messages = [
                SystemMessage(content="You are an expert resume strategist creating a comprehensive tailoring report."),
                HumanMessage(content=report_prompt),
            ]

            response = self.report_model.invoke(messages)
            final_report = str(response.content)

            # Parse report sections
            sections = self._parse_report_sections(final_report)

            return {
                "final_report": final_report,
                "report_sections": sections,
                "current_stage": "complete",
                "research_findings_count": len(sections),
                "messages": [AIMessage(content="Final report generated successfully.")],
            }

        except Exception as e:
            logger.error(f"Report generation failed: {e}")
            return {
                "final_report": f"Error generating report: {e}",
                "current_stage": "complete",
                "messages": [AIMessage(content=f"Report generation failed: {e}")],
            }

    # =========================================================================
    # RESUME DRAFTER NODE
    # =========================================================================

    def resume_drafter_node(self, state: ResearchState) -> dict[str, Any]:
        """Generate tailored resume variants from the synthesis + the source resume.

        Produces flat resume TEXT (one variant per angle) for the diff-review UI. Uses ONLY
        facts from the source resume; the research informs positioning and ATS keywords.
        """
        logger.info("Resume drafter starting")

        source_resume = state.get("source_resume", "") or ""
        positioning = state.get("positioning_strategy", "") or ""
        skill_alignment = state.get("skill_alignment", {}) or {}
        recommendations = state.get("tailored_recommendations", []) or []
        research_summary = self._build_research_summary(state)
        job_title = state.get("job_title", "") or "the target role"
        company_name = state.get("company_name", "") or "the target company"

        angles = RESUME_DRAFT_ANGLES[: max(1, self.num_resume_variants)]
        drafts: list[dict] = []

        for angle in angles:
            prompt = RESUME_DRAFTER_PROMPT.format(
                date=get_today_str(),
                job_title=job_title,
                company_name=company_name,
                angle=angle["instruction"],
                source_resume=source_resume or "(no source resume provided)",
                positioning_strategy=positioning or "(no positioning strategy available)",
                skill_alignment=self._format_skill_alignment(skill_alignment),
                recommendations="\n".join(f"- {r}" for r in recommendations) or "(none)",
                research_summary=research_summary,
            )
            try:
                messages = [
                    SystemMessage(content=RESUME_DRAFTER_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]
                response = self.research_model.invoke(messages)
                drafts.append(
                    {
                        "label": angle["label"],
                        "summary": angle["summary"],
                        "text": str(response.content or "").strip(),
                    }
                )
            except Exception as e:
                logger.error(f"Resume draft '{angle['label']}' failed: {e}")

        logger.info(f"Resume drafter produced {len(drafts)} variant(s)")
        return {
            "resume_drafts": drafts,
            "current_stage": "complete",
            "messages": [AIMessage(content=f"Generated {len(drafts)} tailored resume variant(s).")],
        }

    # =========================================================================
    # HELPER METHODS
    # =========================================================================

    def _execute_sub_agent_research(
        self,
        prompt: str,
        tools_to_use: list[str],
    ) -> dict[str, Any]:
        """Execute research using specified tools.

        Returns dict with research results and metadata.
        """
        # Filter tools
        available_tools = [self.tool_registry[name] for name in tools_to_use if name in self.tool_registry]

        # Bind tools to model
        model_with_tools = self.research_model.bind_tools(available_tools)

        # Create messages
        messages = [
            SystemMessage(content=prompt),
            HumanMessage(content="Begin your research. Use the available tools to gather information."),
        ]

        raw_results = []
        queries_used = 0
        sources = []

        # Iterative tool calling loop
        for _ in range(self.max_searches_per_agent):
            response = model_with_tools.invoke(messages)
            messages.append(response)

            # Check for tool calls
            if not response.tool_calls:
                break

            # Execute tool calls
            for tool_call in response.tool_calls:
                tool_name = tool_call["name"]
                tool_args = tool_call["args"]

                if tool_name in self.tool_registry:
                    try:
                        tool_result = self.tool_registry[tool_name].invoke(tool_args)
                        raw_results.append(
                            {
                                "tool": tool_name,
                                "args": tool_args,
                                "result": tool_result,
                            }
                        )
                        queries_used += 1

                        # Extract URLs as sources
                        if "url" in str(tool_args).lower():
                            sources.append(str(tool_args))

                        # Add tool result to messages
                        from langchain_core.messages import ToolMessage

                        messages.append(
                            ToolMessage(
                                content=str(tool_result),
                                tool_call_id=tool_call["id"],
                            )
                        )

                    except Exception as e:
                        logger.error(f"Tool {tool_name} failed: {e}")
                        from langchain_core.messages import ToolMessage

                        messages.append(
                            ToolMessage(
                                content=f"Error: {e}",
                                tool_call_id=tool_call["id"],
                            )
                        )

        # Get final summary from model
        final_response = self.research_model.invoke(messages)

        return {
            "summary": str(final_response.content),
            "raw_content": "\n\n".join([r["result"] for r in raw_results]),
            "sources": sources,
            "queries_used": queries_used,
        }

    def _mark_task_completed(
        self,
        state: ResearchState,
        agent_name: str,
        output_data: dict,
        queries_used: int,
    ) -> dict[str, Any]:
        """Mark a sub-agent task as completed."""
        updated_tasks = []
        for task in state["sub_agent_tasks"]:
            if task["agent_name"] == agent_name:
                task = SubAgentTask(
                    agent_name=task["agent_name"],
                    status="completed",
                    input_data=task["input_data"],
                    output_data=dict(output_data),
                    error=None,
                )
            updated_tasks.append(task)

        # Map agent name to state field
        field_map = {
            "candidate_profile_researcher": "candidate_research",
            "job_and_company_researcher": "job_company_research",
            "similar_hire_researcher": "similar_hire_research",
        }

        result = {
            "sub_agent_tasks": updated_tasks,
            "total_queries_used": state["total_queries_used"] + queries_used,
            "messages": [AIMessage(content=f"{agent_name} completed.")],
        }

        # Add research output to appropriate field
        field_name = field_map.get(agent_name)
        if field_name:
            result[field_name] = output_data

        return result

    def _mark_task_failed(
        self,
        state: ResearchState,
        agent_name: str,
        error: str,
    ) -> dict[str, Any]:
        """Mark a sub-agent task as failed."""
        updated_tasks = []
        for task in state["sub_agent_tasks"]:
            if task["agent_name"] == agent_name:
                task = SubAgentTask(
                    agent_name=task["agent_name"],
                    status="failed",
                    input_data=task["input_data"],
                    output_data=None,
                    error=error,
                )
            updated_tasks.append(task)

        return {
            "sub_agent_tasks": updated_tasks,
            "messages": [AIMessage(content=f"{agent_name} failed: {error}")],
        }

    def _format_research_for_prompt(self, research: dict) -> str:
        """Format research output for inclusion in prompts."""
        if not research:
            return "No research available."

        # Handle raw_content if available
        if "raw_content" in research and research["raw_content"]:
            return research["raw_content"][:5000]

        # Otherwise format as key-value pairs
        parts = []
        for key, value in research.items():
            if key == "raw_content":
                continue
            if isinstance(value, list):
                parts.append(f"**{key.replace('_', ' ').title()}**:\n" + "\n".join(f"- {v}" for v in value[:10]))
            elif value:
                parts.append(f"**{key.replace('_', ' ').title()}**: {value}")

        return "\n\n".join(parts) if parts else "No research available."

    def _build_research_summary(self, state: ResearchState) -> str:
        """Build comprehensive research summary for report."""
        parts = []

        if state.get("candidate_research"):
            parts.append(
                "## Candidate Research\n" + self._format_research_for_prompt(dict(state["candidate_research"]))
            )

        if state.get("job_company_research"):
            parts.append(
                "## Job and Company Research\n" + self._format_research_for_prompt(dict(state["job_company_research"]))
            )

        if state.get("similar_hire_research"):
            parts.append(
                "## Similar Hire Research\n" + self._format_research_for_prompt(dict(state["similar_hire_research"]))
            )

        return "\n\n---\n\n".join(parts) if parts else "No research available."

    def _format_skill_alignment(self, alignment: dict) -> str:
        """Format skill alignment for report prompt."""
        parts = []
        if alignment.get("matched"):
            parts.append("**Matched Skills**: " + ", ".join(alignment["matched"]))
        if alignment.get("gaps"):
            parts.append("**Skill Gaps**: " + ", ".join(alignment["gaps"]))
        if alignment.get("transferable"):
            parts.append("**Transferable Skills**: " + ", ".join(alignment["transferable"]))
        return "\n".join(parts) if parts else "Skill alignment not yet determined."

    def _parse_report_sections(self, report: str) -> list[dict]:
        """Parse report into sections."""
        sections = []
        lines = report.split("\n")

        current_section = None
        current_content: list[str] = []

        for line in lines:
            if line.startswith("## ") and not line.startswith("### "):
                if current_section:
                    sections.append(
                        {
                            "title": current_section,
                            "content": "\n".join(current_content),
                        }
                    )
                current_section = line.replace("## ", "").strip()
                current_content = []
            elif current_section:
                current_content.append(line)

        # Add last section
        if current_section:
            sections.append(
                {
                    "title": current_section,
                    "content": "\n".join(current_content),
                }
            )

        return sections


def create_research_nodes(
    research_model: ChatOpenAI,
    report_model: ChatOpenAI,
    tools: list[Any],
    max_queries: int = 25,
    max_searches_per_agent: int = 7,
    num_resume_variants: int = 3,
) -> ResearchNodes:
    """Factory function to create research nodes."""
    return ResearchNodes(
        research_model=research_model,
        report_model=report_model,
        tools=tools,
        max_queries=max_queries,
        max_searches_per_agent=max_searches_per_agent,
        num_resume_variants=num_resume_variants,
    )
