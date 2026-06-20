# Talent Promo

Application to help talent to best present themselves.

## Project Structure

```
talent-promo/
├── apps/
│   ├── web/          # Next.js frontend
│   └── api/          # FastAPI backend
│       └── agents/   # Standalone AI agents (framework-agnostic)
├── packages/
│   └── shared/       # Shared types and utilities
└── temporal/         # Temporal workflows and activities (orchestration only)
```

## Getting Started

### Prerequisites

- Node.js 18+
- Python 3.11+
- pnpm

### Development

#### Backend Setup (Python)

1. Create virtual environment:

```bash
cd apps/api
python3 -m venv venv
```

2. Activate virtual environment:

```bash
# macOS/Linux
source venv/bin/activate

# Windows
venv\Scripts\activate
```

3. Install dependencies (in the `apps/api` directory):

```bash
pip install -r requirements.txt
```

4. Set environment variables:

```bash
export OPENAI_API_KEY=sk-your-key-here
export TAVILY_API_KEY=tvly-your-key-here  # Optional: Required for deep research mode
```

For deep research functionality, you'll need a Tavily API key from [tavily.com](https://tavily.com/)

5. Run the API server:

```bash
uvicorn main:app --reload
```

The API will be available at `http://localhost:8000`

To deactivate the virtual environment when done:

```bash
deactivate
```

#### Frontend Setup (Node.js)

```bash
pnpm install
pnpm --filter web dev
```

The web app will be available at `http://localhost:3000`

## Tech Stack

- **Frontend**: Next.js 14, React, TypeScript
- **Backend**: FastAPI, Python
- **Workflows**: Temporal
- **AI**: OpenAI Agents SDK, LangGraph
- **Search**: Tavily API

## Features

### Research Agents

The application provides two research modes:

#### 1. Simple Research (`/api/research-agent/analyze`)
- Fast, focused research using OpenAI Agents SDK
- Best for quick job description analysis
- Returns role summary, requirements, and skills
- Execution time: ~30-60 seconds

#### 2. Deep Research (`/api/research-agent/deep-analyze`)
- Comprehensive research using LangGraph multi-agent architecture
- In-depth analysis of job postings, company, culture, and compensation
- Features:
  - **Multi-agent coordination**: Supervisor delegates tasks to specialized researchers
  - **Parallel research**: Multiple searches executed simultaneously
  - **6 Research categories**:
    - Job posting analysis (requirements, responsibilities)
    - Company background (history, products, market position)
    - Financial health (funding, revenue, stability)
    - Company culture (values, work environment, reviews)
    - Team composition (hiring managers, coworkers)
    - Compensation (salary ranges, benefits, equity)
  - **Quality control**: Reflection loops to identify and fill information gaps
  - **Web search**: 15-25 Tavily API queries for comprehensive data
- Execution time: ~5-10 minutes

### Deep Research Workflow

The deep research agent uses a sophisticated LangGraph workflow inspired by [open_deep_research](https://github.com/langchain-ai/open_deep_research):

```
Planning → Research → Reflection → Compilation
    ↓          ↑           ↓
    └──────────┴───────────┘
       (Loop until quality threshold met)
```

1. **Planning**: Supervisor creates research tasks for each category
2. **Research**: Specialized researchers execute web searches with AI summarization
3. **Reflection**: Quality reviewer with compression identifies gaps in findings
4. **Compilation**: Synthesizes findings into structured report with executive summary

**Multi-Model Architecture** (following open_deep_research pattern):
- **Summarization Model** (`gpt-5-mini`): Fast processing of search results (uses `temperature=0.1`)
- **Research Model** (`gpt-5`): Deep analysis and quality assessment with most powerful model (uses `reasoning_effort=high`)
- **Compression Model** (`gpt-5-mini`): Efficient context window management (uses `temperature=0.1`)
- **Report Model** (`gpt-5-mini`): High-quality final report generation (uses `temperature=0.1`)

This architecture optimizes cost and quality by using fast, efficient models for summarization/compression and powerful models for research and reporting.

**Note**: GPT-5 (o1 series) uses different parameters - `reasoning_effort` instead of `temperature`. The system automatically uses the correct parameters for each model.

### API Usage

#### Start Deep Research
```bash
POST /api/research-agent/deep-analyze
{
  "job_url": "https://company.com/careers/job-123",
  "company_name": "Acme Corp",
  "job_title": "Senior Software Engineer",
  "research_depth": "deep"  # or "fast"
}
```

Returns a `workflow_id` for tracking progress.

#### Check Research Status
```bash
GET /api/research-agent/deep-status/{workflow_id}
```

Returns:
- `status`: "running", "completed", or "failed"
- `result`: Complete research report with all sections (when completed)
- `total_queries_used`: Number of web searches performed
- `research_findings_count`: Number of findings collected

### Configuration

Environment variables (add to `.env` file):

```bash
# Required
OPENAI_API_KEY=sk-your-key-here

# Required for deep research
TAVILY_API_KEY=tvly-your-key-here

# Optional - Deep research settings
MAX_RESEARCH_QUERIES=25      # Maximum web searches per session
MAX_RESEARCH_ITERATIONS=3    # Maximum reflection loops

# Temporal settings
TEMPORAL_ADDRESS=localhost:7233
TEMPORAL_NAMESPACE=default
TEMPORAL_TASK_QUEUE=research-task-queue
```
