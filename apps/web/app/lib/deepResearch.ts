// Typed client for the deep-research (resume tailoring) backend.

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

export type ResumeVersion = {
  id: string;
  label: string;
  summary: string;
  text: string;
};

export type DeepResultResponse = {
  workflow_id: string;
  status: "running" | "completed" | "failed";
  stage?: string | null;
  versions?: ResumeVersion[];
  drafts?: Record<string, string>;
  error?: string | null;
};

export type StartDeepAnalysisInput = {
  jobUrl: string;
  sourceResume: string;
  linkedinUrl?: string;
  candidateName?: string;
  companyName?: string;
  jobTitle?: string;
};

/** Kick off a tailoring run; returns the Temporal workflow id to poll/render. */
export async function startDeepAnalysis(
  input: StartDeepAnalysisInput,
): Promise<{ workflowId: string }> {
  const response = await fetch(`${apiBaseUrl}/api/research-agent/deep-analyze`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      job_url: input.jobUrl,
      source_resume: input.sourceResume,
      linkedin_url: input.linkedinUrl ?? "",
      candidate_name: input.candidateName ?? "",
      company_name: input.companyName ?? "",
      job_title: input.jobTitle ?? "",
    }),
  });
  if (!response.ok) {
    throw new Error(`deep-analyze failed: ${response.status}`);
  }
  const data = (await response.json()) as { workflow_id: string };
  return { workflowId: data.workflow_id };
}

/** Fetch the UI-shaped result for a run (versions + drafts) once complete. */
export async function fetchDeepResult(workflowId: string): Promise<DeepResultResponse> {
  const response = await fetch(
    `${apiBaseUrl}/api/research-agent/deep-result/${encodeURIComponent(workflowId)}`,
  );
  if (!response.ok) {
    throw new Error(`deep-result failed: ${response.status}`);
  }
  return (await response.json()) as DeepResultResponse;
}
