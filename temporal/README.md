# Temporal Workflows

This directory contains Temporal workflow definitions and activities for orchestrating long-running, fault-tolerant processes.

## Architecture Philosophy

Temporal handles **orchestration** only. The actual business logic lives in standalone agents:

```
┌─────────────────────────────────────────────────┐
│  Temporal (Orchestration Layer)                 │
│  - Workflows: Coordinate activities             │
│  - Activities: Call agents                      │
│  - No business logic here!                      │
└─────────────────────────────────────────────────┘
                    ↓ calls
┌─────────────────────────────────────────────────┐
│  Agents (Business Logic Layer)                  │
│  - apps/api/agents/deep_research/               │
│  - Self-contained, framework-agnostic           │
│  - Can be used independently of Temporal        │
└─────────────────────────────────────────────────┘
```

## Structure

```
temporal/
├── workflows/                    # Workflow definitions
│   ├── research_workflow.py     # Simple research workflow
│   └── deep_research_workflow.py # Deep research workflow
├── activities/                   # Activity definitions
│   └── deep_research_activities.py # Wraps deep research agent
└── worker.py                     # Worker process
```

## Key Principle

**Temporal activities are thin wrappers** around agents. They:
1. Accept input
2. Call the agent
3. Return output

Example:

```python
@activity.defn
async def run_deep_research_activity(input_data):
    # Create agent (from apps/api/agents)
    agent = DeepResearchAgent(config)
    
    # Call agent (hides all complexity)
    result = await agent.research(...)
    
    # Return result
    return result
```

This keeps Temporal code clean and the agents reusable!

## Running the Worker

```bash
cd temporal
python worker.py
```

## Adding New Workflows

1. Create agent in `apps/api/agents/` (business logic)
2. Create workflow in `temporal/workflows/` (orchestration)
3. Create activity in `temporal/activities/` (thin wrapper)
4. Register in `worker.py`

The agent should be usable **without Temporal** - test it independently first!
