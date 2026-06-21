"""Tests for Resume Tailor Pro agent and workflow."""

from unittest.mock import MagicMock, patch

import pytest
from apps.api.research_agents.deep_research import DeepResearchAgent, DeepResearchConfig
from apps.api.research_agents.deep_research.state import create_initial_state


class TestDeepResearchState:
    """Tests for research state management."""

    def test_create_initial_state(self):
        """Test creating initial research state."""
        state = create_initial_state(
            job_url="https://example.com/job",
            linkedin_url="https://linkedin.com/in/johndoe",
            candidate_name="John Doe",
            company_name="Acme Corp",
            job_title="Software Engineer",
        )

        assert state["job_url"] == "https://example.com/job"
        assert state["linkedin_url"] == "https://linkedin.com/in/johndoe"
        assert state["candidate_name"] == "John Doe"
        assert state["company_name"] == "Acme Corp"
        assert state["job_title"] == "Software Engineer"
        assert state["current_stage"] == "initializing"
        assert state["total_queries_used"] == 0
        assert len(state["sub_agent_tasks"]) == 3  # All three sub-agents

    def test_initial_state_without_linkedin(self):
        """Test initial state without LinkedIn URL."""
        state = create_initial_state(
            job_url="https://example.com/job",
            company_name="Acme Corp",
            job_title="Software Engineer",
        )

        # Should only have 2 sub-agents (no candidate researcher without LinkedIn)
        assert len(state["sub_agent_tasks"]) == 2
        agent_names = [t["agent_name"] for t in state["sub_agent_tasks"]]
        assert "candidate_profile_researcher" not in agent_names
        assert "job_and_company_researcher" in agent_names
        assert "similar_hire_researcher" in agent_names


class TestResearchTools:
    """Tests for research tools."""

    @pytest.fixture
    def mock_exa_client(self):
        """Mock Exa client."""
        with patch("apps.api.research_agents.deep_research.tools.Exa") as mock:
            yield mock

    @pytest.fixture
    def mock_tavily_client(self):
        """Mock Tavily client."""
        with patch("apps.api.research_agents.deep_research.tools.TavilyClient") as mock:
            yield mock

    def test_create_research_tools(self, mock_exa_client, mock_tavily_client):
        """Test creating research tools."""
        from apps.api.research_agents.deep_research.tools import create_research_tools

        tools = create_research_tools(exa_api_key="test-exa-key", tavily_api_key="test-tavily-key", max_results=5)

        # Should expose all 8 progressive-disclosure tools
        assert len(tools) == 8

        # Check tool names match the real registry (these are what sub-agents bind to)
        tool_names = {tool.name for tool in tools}
        assert tool_names == {
            "exa_discover",
            "exa_linkedin_discover",
            "exa_find_similar",
            "exa_get_highlights",
            "exa_linkedin_preview",
            "exa_get_contents",
            "tavily_deep_search",
            "think_tool",
        }

    def test_subagent_tool_lists_exist_in_registry(self, mock_exa_client, mock_tavily_client):
        """Every sub-agent tool allow-list must resolve against the real tool registry.

        Regression guard for the stale-tool-name bug that left every sub-agent with zero
        tools, so the model emitted no tool calls and no research happened.
        """
        from apps.api.research_agents.deep_research.nodes import (
            CANDIDATE_PROFILE_TOOLS,
            JOB_AND_COMPANY_TOOLS,
            SIMILAR_HIRE_TOOLS,
        )
        from apps.api.research_agents.deep_research.tools import create_research_tools

        tools = create_research_tools(exa_api_key="test-exa-key", tavily_api_key="test-tavily-key")
        registry = {tool.name for tool in tools}

        required = set(CANDIDATE_PROFILE_TOOLS) | set(JOB_AND_COMPANY_TOOLS) | set(SIMILAR_HIRE_TOOLS)
        missing = required - registry
        assert not missing, f"Sub-agent tools missing from registry: {sorted(missing)}"

    @pytest.mark.asyncio
    async def test_agent_interface(self, monkeypatch):
        """Test the DeepResearchAgent interface."""
        config = DeepResearchConfig(
            openai_api_key="test-openai-key", exa_api_key="test-exa-key", tavily_api_key="test-tavily-key"
        )

        agent = DeepResearchAgent(config)

        # Verify agent is created
        assert agent.config == config

        # Verify convenience factory (env-based)
        monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
        monkeypatch.setenv("EXA_API_KEY", "exa-key")
        monkeypatch.setenv("TAVILY_API_KEY", "tavily-key")
        agent2 = DeepResearchAgent.from_env()
        assert agent2.config.openai_api_key == "openai-key"
        assert agent2.config.exa_api_key == "exa-key"
        assert agent2.config.tavily_api_key == "tavily-key"


class TestDeepResearchConfig:
    """Tests for deep research configuration."""

    def test_config_defaults(self):
        """Test configuration with default values."""
        config = DeepResearchConfig(
            openai_api_key="test-openai-key", exa_api_key="test-exa-key", tavily_api_key="test-tavily-key"
        )

        assert config.openai_api_key == "test-openai-key"
        assert config.exa_api_key == "test-exa-key"
        assert config.tavily_api_key == "test-tavily-key"
        assert config.research_model == "gpt-4o"
        assert config.temperature == 0.1
        assert config.max_queries == 25
        assert config.max_iterations == 3
        assert config.research_depth == "deep"

    def test_config_custom_values(self):
        """Test configuration with custom values."""
        config = DeepResearchConfig(
            openai_api_key="test-key",
            exa_api_key="test-exa-key",
            tavily_api_key="test-tavily-key",
            research_model="gpt-4o-mini",
            temperature=0.5,
            max_queries=10,
            max_iterations=2,
            research_depth="fast",
        )

        assert config.research_model == "gpt-4o-mini"
        assert config.temperature == 0.5
        assert config.max_queries == 10
        assert config.max_iterations == 2
        assert config.research_depth == "fast"


class TestResearchNodes:
    """Tests for research workflow nodes."""

    @pytest.fixture
    def mock_model(self):
        """Mock language model."""
        mock_response = MagicMock()
        mock_response.content = "Mock content"
        mock_response.tool_calls = []
        mock = MagicMock()
        mock.invoke = MagicMock(return_value=mock_response)
        mock.bind_tools = MagicMock(return_value=mock)
        return mock

    @pytest.fixture
    def mock_tools(self):
        """Mock research tools."""
        tools = []
        for name in [
            "exa_discover",
            "exa_linkedin_discover",
            "exa_find_similar",
            "exa_get_highlights",
            "exa_linkedin_preview",
            "exa_get_contents",
            "tavily_deep_search",
            "think_tool",
        ]:
            tool = MagicMock()
            tool.name = name
            tool.invoke = MagicMock(return_value="Mock search result")
            tools.append(tool)
        return tools

    @pytest.mark.asyncio
    async def test_parallel_research_runs_all_pending(self, mock_model, mock_tools):
        """parallel_research_node runs all pending sub-agents concurrently and merges them."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        nodes = create_research_nodes(
            research_model=mock_model,
            report_model=mock_model,
            tools=mock_tools,
        )

        state = create_initial_state(
            job_url="https://example.com/job",
            linkedin_url="https://linkedin.com/in/johndoe",
            candidate_name="John Doe",
            company_name="Acme Corp",
            job_title="Software Engineer",
        )

        result = await nodes.parallel_research_node(state)

        assert result["current_stage"] == "synthesizing"
        # All three sub-agents (linkedin + company present) were attempted and resolved
        statuses = [t["status"] for t in result["sub_agent_tasks"]]
        assert all(s in ("completed", "failed") for s in statuses)
        # The mock model returns content with no tool calls, so research outputs are produced
        assert "job_company_research" in result

    def test_synthesis_uses_structured_output(self, mock_tools):
        """synthesis_node populates skill_alignment/recommendations from forced-schema output."""
        from apps.api.research_agents.deep_research.nodes import (
            SkillAlignmentResult,
            SynthesisResult,
            create_research_nodes,
        )

        structured = SynthesisResult(
            skill_alignment=SkillAlignmentResult(matched=["Python"], gaps=["Go"], transferable=["Java"]),
            positioning_strategy="Lead with backend systems depth.",
            tailored_recommendations=["Emphasize Python platform work"],
        )
        structured_runnable = MagicMock()
        structured_runnable.invoke = MagicMock(return_value=structured)

        model = MagicMock()
        model.with_structured_output = MagicMock(return_value=structured_runnable)
        model.bind_tools = MagicMock(return_value=model)

        nodes = create_research_nodes(research_model=model, report_model=model, tools=mock_tools)
        state = create_initial_state(job_url="https://example.com/job", company_name="Acme", job_title="SWE")

        result = nodes.synthesis_node(state)

        assert result["skill_alignment"] == {"matched": ["Python"], "gaps": ["Go"], "transferable": ["Java"]}
        assert result["tailored_recommendations"] == ["Emphasize Python platform work"]
        assert result["positioning_strategy"] == "Lead with backend systems depth."
        assert result["current_stage"] == "generating_recommendations"

    def test_resume_drafter_produces_variants(self, mock_model, mock_tools):
        """resume_drafter_node should emit one well-shaped draft per requested variant."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        nodes = create_research_nodes(
            research_model=mock_model,
            report_model=mock_model,
            tools=mock_tools,
            num_resume_variants=2,
        )

        state = create_initial_state(
            job_url="https://example.com/job",
            company_name="Acme Corp",
            job_title="Software Engineer",
            source_resume="Jane Doe\nEngineer at Foo\n- Built X",
        )
        state["positioning_strategy"] = "Lead with measurable impact."

        result = nodes.resume_drafter_node(state)

        assert result["current_stage"] == "complete"
        drafts = result["resume_drafts"]
        assert len(drafts) == 2  # capped to num_resume_variants
        for draft in drafts:
            assert set(draft.keys()) == {"label", "summary", "text"}
            assert draft["text"]  # non-empty (mock model content)
        # Distinct angles -> distinct labels
        assert len({d["label"] for d in drafts}) == 2

    def test_resume_drafter_handles_empty_source_resume(self, mock_model, mock_tools):
        """Drafter must still produce variants (a template) when no source resume is given."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        nodes = create_research_nodes(
            research_model=mock_model,
            report_model=mock_model,
            tools=mock_tools,
            num_resume_variants=1,
        )
        state = create_initial_state(job_url="https://example.com/job", job_title="SWE")

        result = nodes.resume_drafter_node(state)

        assert len(result["resume_drafts"]) == 1

    @pytest.mark.asyncio
    async def test_parallel_research_survives_a_crashed_subagent(self, mock_model, mock_tools, monkeypatch):
        """A crashed researcher is skipped; the survivors still merge (current_stage advances)."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        nodes = create_research_nodes(research_model=mock_model, report_model=mock_model, tools=mock_tools)

        def boom(_state):
            raise RuntimeError("candidate crashed")

        monkeypatch.setattr(nodes, "candidate_profile_researcher_node", boom)

        state = create_initial_state(
            job_url="https://example.com/job",
            linkedin_url="https://linkedin.com/in/j",
            company_name="Acme",
            job_title="SWE",
        )

        result = await nodes.parallel_research_node(state)

        assert result["current_stage"] == "synthesizing"
        assert "job_company_research" in result  # surviving researcher merged

    def test_synthesis_falls_back_to_plain_text(self, mock_tools):
        """When the structured call fails, synthesis still advances using a free-text summary."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        structured = MagicMock()
        structured.invoke = MagicMock(side_effect=RuntimeError("schema unsupported"))
        plain = MagicMock()
        plain.content = "Plain synthesis text"
        model = MagicMock()
        model.with_structured_output = MagicMock(return_value=structured)
        model.invoke = MagicMock(return_value=plain)
        model.bind_tools = MagicMock(return_value=model)

        nodes = create_research_nodes(research_model=model, report_model=model, tools=mock_tools)
        state = create_initial_state(job_url="https://example.com/job", company_name="Acme", job_title="SWE")

        result = nodes.synthesis_node(state)

        assert result["current_stage"] == "generating_recommendations"
        assert result["positioning_strategy"] == "Plain synthesis text"

    def test_synthesis_advances_even_when_all_calls_fail(self, mock_tools):
        """Both structured and plain synthesis failing still advances the stage (no dead-end)."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        structured = MagicMock()
        structured.invoke = MagicMock(side_effect=RuntimeError("schema down"))
        model = MagicMock()
        model.with_structured_output = MagicMock(return_value=structured)
        model.invoke = MagicMock(side_effect=RuntimeError("model down"))
        model.bind_tools = MagicMock(return_value=model)

        nodes = create_research_nodes(research_model=model, report_model=model, tools=mock_tools)
        state = create_initial_state(job_url="https://example.com/job")

        result = nodes.synthesis_node(state)

        assert result["current_stage"] == "generating_recommendations"

    def test_execute_runs_tool_loop_counts_queries_and_extracts_urls(self, mock_tools):
        """The tool-calling loop runs a search tool, counts the query, and captures the URL."""
        from apps.api.research_agents.deep_research.nodes import create_research_nodes

        first = MagicMock()
        first.tool_calls = [{"name": "exa_discover", "args": {"query": "x"}, "id": "t1"}]
        first.content = ""
        second = MagicMock()
        second.tool_calls = []
        second.content = "done"

        model = MagicMock()
        model.bind_tools = MagicMock(return_value=model)
        model.invoke = MagicMock(side_effect=[first, second, second])

        nodes = create_research_nodes(research_model=model, report_model=model, tools=mock_tools)
        nodes.tool_registry["exa_discover"].invoke = MagicMock(return_value="see https://example.com/p")

        result = nodes._execute_sub_agent_research("prompt", ["exa_discover"], output_schema=None)

        assert result["queries_used"] == 1  # exa_discover counts; think_tool would not
        assert "https://example.com/p" in result["sources"]
        assert result["summary"] == "done"

    @pytest.mark.asyncio
    async def test_research_threads_source_resume_to_drafts(self, mock_tools, monkeypatch):
        """End-to-end: source_resume reaches the drafter prompt and produces resume_drafts."""
        from apps.api.research_agents.deep_research import DeepResearchAgent, DeepResearchConfig
        from apps.api.research_agents.deep_research import graph as graph_mod

        captured: list[str] = []

        class FakeResp:
            content = "generated resume text"
            tool_calls: list = []

        class FakeStructured:
            def __init__(self, schema):
                self._schema = schema

            def invoke(self, _messages):
                return self._schema()

        class FakeModel:
            def bind_tools(self, _tools):
                return self

            def with_structured_output(self, schema):
                return FakeStructured(schema)

            def invoke(self, messages):
                captured.append(" ".join(str(getattr(m, "content", "")) for m in messages))
                return FakeResp()

        monkeypatch.setattr(graph_mod, "ChatOpenAI", lambda **kwargs: FakeModel())
        monkeypatch.setattr(graph_mod, "create_research_tools", lambda **kwargs: mock_tools)

        config = DeepResearchConfig(openai_api_key="k", exa_api_key="k", tavily_api_key="k", num_resume_variants=1)
        agent = DeepResearchAgent(config)

        result = await agent.research(
            job_url="https://example.com/job",
            company_name="Acme",
            job_title="SWE",
            source_resume="UNIQUE_RESUME_MARKER_12345",
        )

        assert len(result["resume_drafts"]) >= 1
        assert any("UNIQUE_RESUME_MARKER_12345" in prompt for prompt in captured)


class TestDeepResearchWorkflow:
    """Tests for deep research Temporal workflow."""

    @pytest.fixture
    def mock_activity(self):
        """Mock deep research activity."""
        with patch("temporal.workflows.deep_research_workflow.run_deep_research_activity") as mock:
            yield mock

    def test_workflow_request_model(self):
        """Test workflow request model validation."""
        from temporal.workflows.deep_research_workflow import DeepResearchRequest

        request = DeepResearchRequest(
            job_url="https://example.com/job",
            company_name="Acme Corp",
            job_title="Software Engineer",
            research_depth="deep",
        )

        assert request.job_url == "https://example.com/job"
        assert request.company_name == "Acme Corp"
        assert request.job_title == "Software Engineer"
        assert request.research_depth == "deep"


class TestDeepResearchActivity:
    """Tests for deep research Temporal activity."""

    @pytest.mark.asyncio
    async def test_activity_input_model(self):
        """Test activity input model."""
        from temporal.activities.deep_research_activities import DeepResearchActivityInput

        input_data = DeepResearchActivityInput(
            job_url="https://example.com/job",
            linkedin_url="https://linkedin.com/in/johndoe",
            candidate_name="John Doe",
            company_name="Acme Corp",
            job_title="Software Engineer",
            research_depth="fast",
        )

        assert input_data.job_url == "https://example.com/job"
        assert input_data.linkedin_url == "https://linkedin.com/in/johndoe"
        assert input_data.research_depth == "fast"

    @pytest.mark.asyncio
    async def test_activity_output_model(self):
        """Test activity output model."""
        from temporal.activities.deep_research_activities import DeepResearchActivityOutput

        output = DeepResearchActivityOutput(
            final_report="# Research Report",
            report_sections=[
                {
                    "title": "Job Posting",
                    "content": "Analysis...",
                }
            ],
            total_queries_used=15,
            research_findings_count=20,
            candidate_research={"name": "John Doe"},
            job_company_research={"company_name": "Acme Corp"},
            similar_hire_research=None,
        )

        assert output.total_queries_used == 15
        assert output.research_findings_count == 20
        assert len(output.report_sections) == 1
        assert output.candidate_research is not None
        assert output.job_company_research is not None


class TestDeepResearchActivityErrors:
    """Deterministic failures in the activity must surface as non-retryable."""

    @pytest.mark.asyncio
    async def test_missing_api_key_raises_non_retryable(self, monkeypatch):
        """A missing API key is deterministic — retrying can't help, so it must be
        non-retryable (this is what turned a fast failure into a ~6-min retry bomb)."""
        from temporal.activities import deep_research_activities as acts
        from temporalio import activity
        from temporalio.exceptions import ApplicationError

        class _Settings:
            openai_api_key = ""  # missing -> deterministic failure
            exa_api_key = "exa"
            tavily_api_key = "tavily"

        # Run the activity body outside a Temporal worker: stub heartbeat + settings.
        monkeypatch.setattr(activity, "heartbeat", lambda *a, **k: None)
        monkeypatch.setattr(acts, "get_settings", lambda: _Settings())

        input_data = acts.DeepResearchActivityInput(job_url="https://example.com/job")

        with pytest.raises(ApplicationError) as exc_info:
            await acts.run_deep_research_activity(input_data)

        assert exc_info.value.non_retryable is True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
