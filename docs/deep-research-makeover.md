# Deep-Research (Resume Production) Orchestration Makeover

Branch: `feat/deep-research-makeover`

## Why

A real resume-production run took ~6 minutes and then **failed**. An audit of the
orchestration found that the pipeline is both **slow** and **unreliable**, and — most
surprisingly — **does no real research at all today** because of a tool-name bug.

### Current architecture (verified in source)

```
HTTP router ──> Temporal workflow ──> ONE monolithic activity ──> LangGraph star-graph
/deep-analyze   DeepResearchWorkflow   run_deep_research_activity   orchestrator ⇄ 3 sub-agents (SERIAL)
                                                                    ─> synthesis ─> report
```

- `apps/api/routers/research_agent.py` — POST `/deep-analyze` starts the workflow and returns
  immediately; UI polls GET `/deep-status/{id}`. Both endpoints open a **fresh** `Client.connect`
  on every call (L325-328, L385-388). No SSE.
- `temporal/workflows/deep_research_workflow.py` — a single `execute_activity` with
  `start_to_close=15min`, `heartbeat=30s`, `RetryPolicy(maximum_attempts=3)` and **no**
  `non_retryable_error_types` (L107-117).
- `temporal/activities/deep_research_activities.py` — validates keys (retryable `ValueError`),
  runs the whole graph in one activity, reads `result["..."]` with `[]` indexing (KeyError risk).
- `apps/api/research_agents/deep_research/graph.py` — star/hub graph: every sub-agent edges
  **unconditionally** back to the orchestrator (L150-152), so the 3 **independent** sub-agents run
  **strictly sequentially**. `ChatOpenAI` built with no timeout (L89-99). Bare `compile()` — no
  checkpointer (L168).

### Confirmed defects

| # | Defect | Evidence |
|---|--------|----------|
| 1 | **Tool-name mismatch → no research happens.** `tools_to_use` uses names that don't exist in the registry, so `available_tools` is always empty. | `nodes.py:188/257/331` vs registry `tools.py:439-452`; filter `nodes.py:478-482` |
| 2 | **Phantom structured fields.** Nodes read `result.get("experiences"/"skills"/"requirements"...)` but the helper only returns `summary/raw_content/sources/queries_used`. | `nodes.py:196-203,264-273` vs `543-548` |
| 3 | **Stub extractors.** `_extract_skill_alignment`/`_extract_recommendations` return hardcoded empties. | `nodes.py:635-647` |
| 4 | **Retry storm = the ~6-min bomb.** Deterministic failures retry 3× with 5-60s backoff; no `non_retryable_error_types`. | `deep_research_workflow.py:112-116`; activity re-raises all `153-155` |
| 5 | **No timeouts anywhere.** `ChatOpenAI` and Exa/Tavily have no request timeout (`httpx` imported, unused). | `graph.py:89-99`; `tools.py:30,81-82` |
| 6 | **Serial sub-agents.** Star-graph forces the 3 independent researchers to run back-to-back. | `graph.py:150-152` |
| 7 | **Per-call client churn.** Fresh `Client.connect` per start and per poll (~180/run); can surface a live workflow as a 404 failure. | `research_agent.py:325-328,385-388` |
| 8 | **No checkpointer.** Each retry re-runs the whole graph from scratch, re-spending tokens. | `graph.py:168` |

## Design decision: hard-code the engine, borrow the patterns

We evaluated three orchestration models (Claude-Code-style "dynamic" planner, fixed
Temporal DAG, and a hybrid plan-as-data). **Verdict: hard-code the orchestration engine;
borrow the dynamic-workflow *patterns*, not the model-authored plan.**

- The resume pipeline's **shape is fixed** (research → synthesize → draft → refine → finalize);
  the only real per-request variance is two booleans (`has linkedin_url`, `has company_name`),
  already in `state.py:148-185`. The adaptive work is *content*, which lives inside activities and
  is invisible to Temporal's determinism contract regardless of design.
- A per-request **planner LLM** would add the exact three costs we're fighting: latency (a
  2-4s serial hop before research), token cost, and **nondeterminism** (breaks golden tests,
  forces `workflow.patched` versioning). And every planner design needs a hard-coded
  `DEFAULT_PLAN` fallback — *which is the fixed DAG* — so we must build it anyway.
- **Rule:** a model may decide *content* inside an activity; it must never decide *control flow*
  (which stages, order, fan-out membership, loop counts).
- **Graduate to a bounded planner later** only if a concrete effort-allocation need appears that
  the booleans can't express (e.g. "skip similar-hire for a no-footprint employer").

**Borrow:** `parallel()` fan-out (3 researchers), forced-schema structured output, bounded
loop-until-good refine, scoped adversarial/fabrication verify on claim-bearing sections, parallel
section drafting + streaming, journaling (granular idempotent activities).
**Skip:** per-request planner authoring control flow, per-request section re-authoring,
plan-versioning, broad N-skeptic judge panels, loop-until-dry, speculative knobs.

## Target wall-clock

| | Now | After roadmap |
|---|---|---|
| Time-to-first-content | == time-to-complete (~90-180s) | **~1-3s** (first SSE event); first tokens ~15-35s |
| Time-to-complete (cold) | ~90-180s | **~40-70s** |
| Time-to-complete (warm cache) | — | **~25-45s** |
| Failure tail | ~6+ min (retry bomb) | bounded by timeouts (no amplification) |

Net: **~2.5-4× faster to complete, ~30-60× better perceived.**

## Roadmap

### Phase 1 — Quick wins: correctness + stop the bleeding  *(in progress)*
Fork-independent. Makes the pipeline actually work and removes the 6-min bomb.

1. **Fix tool names** (`nodes.py:188/257/331`) to the registry names the prompts already
   instruct, + a boot-time assertion that every requested tool resolves.
2. **LLM timeouts** + `max_retries` on both `ChatOpenAI` (`graph.py:89-99`); add a config field.
3. **Harden Temporal retry**: `non_retryable_error_types` + lower `maximum_attempts`
   (`deep_research_workflow.py:112-116`); raise non-retryable errors for missing keys / missing
   result keys (`deep_research_activities.py:94-99,133-135`).
4. **Cache the Temporal client** for the deep endpoints (`research_agent.py:325-328,385-388`).
5. **Regression tests**: tool-registry coverage + non-retryable-on-missing-keys; run the suite.

### Phase 2 — Streaming (SSE)  *(design-fork: SLO priority)*
GET `/deep-stream`: phase/heartbeat events, then token-level synthesis + report. Biggest
*perceived* win.

### Phase 3 — Parallel fan-out + async + structured output  *(design-fork: restructure off LangGraph?)*
Async sub-agents (`ainvoke` + `gather` over tool_calls); split the monolith into granular
per-sub-agent Temporal activities fanned out via `asyncio.gather` (membership from the two
booleans); forced-schema output emitting evidence IDs (kills defects 2 & 3). The real ~3× win.

### Phase 4 — Model tiering + budget caps
Fast/mini model for the research tool-loop; strong model only for synthesis; enforce a real
`max_queries` hard-stop; lower `max_searches_per_task` 7→3-4.

### Phase 5 — Section parallelism + refine loop + checkpointer + caching  *(design-fork: fabrication policy)*
Parallel/streamed section drafting; bounded loop-until-clean refine with a fabrication critic
grounded against evidence IDs; LangGraph checkpointer + per-activity idempotency; optional
research caching with differentiated TTLs.

## Decisions

1. ✅ **SLO priority** — **streaming first, then fan-out** (Phase 2 → Phase 3). Felt win first
   (TTFC ~1-3s), real compute cut follows.
2. ✅ **Fan-out approach** — **restructure off the LangGraph star-graph into granular Temporal
   activities** (per-sub-agent activities via `asyncio.gather`; per-unit retries + checkpointing).
3. ⏳ **Fabrication policy** when a claim can't be grounded within the refine cap — fail,
   `needs-review`, or drop the section? *(needed at Phase 5)*
4. ⏳ **Multi-variant resume output** — real requirement or skip? *(needed at Phase 5)*

---

## FINAL DISPOSITION (2026-07-02): branch ARCHIVED — do not merge

**Owner decision:** this branch will NOT be merged. V2 starts from scratch off current `main`.
Treat this branch as a **parts depot + lessons record**, not a deliverable.

Why (three independent reasons):
1. **Product shape** — the flow here auto-drafts immediately after research, skipping the designed
   Conversation (Q&A) stage. Drafting without user-provided evidence is a rewording engine, not the
   concierge product. Drafting must come AFTER Q&A.
2. **Production safety** — the hosted product is on Vercel with auto-deploy from `main`. Merging
   would immediately ship: a homepage swap (demo diff UI), global style changes to every page, a
   dependency big-bang (pydantic 2.7→2.12, temporalio 1.6→1.18, +langchain stack), and a
   pnpm lockfile bumped to v9.0 while CI pins pnpm 8 (build/CI breakage near-certain).
3. **V2 architecture** — the next version is evidence-first (multi-resume claim corpus → judge-gated
   tailoring), which restructures this flow anyway.

What IS validated and worth mining later (live smoke test passed, ~75s end-to-end):
- Parallel research fan-out (asyncio.gather over sub-agents), structured extraction via
  with_structured_output, the drafter node (as a renderer), resume_adapter + /deep-result shape,
  the diff-review UI, tests (52 py + 4 e2e), working pre-commit config.

Hard-won bugs to not re-learn (found only by the live run; unit tests were green):
- `workflow.RetryPolicy` does not exist — use `temporalio.common.RetryPolicy`. A bad reference in
  workflow code crashes the workflow task and retries silently forever (stuck RUNNING).
- `client.get_workflow_handle(id)` without `result_type=` deserializes results to plain dicts —
  attribute access on the expected pydantic model fails only at runtime.
- `temporal` CLI on macOS may need `--address 127.0.0.1:7233` (IPv6 localhost resolution).
