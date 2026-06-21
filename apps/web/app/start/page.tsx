"use client";

import { type ChangeEvent, type FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

import { startDeepAnalysis } from "../lib/deepResearch";

const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
const MAX_RESUME_CHARS = 50000;

export default function StartPage() {
  const router = useRouter();
  const [sourceResume, setSourceResume] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [jobTitle, setJobTitle] = useState("");
  const [linkedinUrl, setLinkedinUrl] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const tooLong = sourceResume.length > MAX_RESUME_CHARS;
  const canSubmit = sourceResume.trim().length > 0 && jobUrl.trim().length > 0 && !tooLong && !submitting;

  const handleFileUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setUploading(true);
    setError(null);
    try {
      const formData = new FormData();
      formData.append("file", file);
      const response = await fetch(`${apiBaseUrl}/documents/parse`, { method: "POST", body: formData });
      if (!response.ok) {
        throw new Error(`Couldn't parse that file (${response.status}).`);
      }
      const data = (await response.json()) as { text?: string };
      setSourceResume((data.text ?? "").slice(0, MAX_RESUME_CHARS));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't parse that file.");
    } finally {
      setUploading(false);
      event.target.value = ""; // allow re-uploading the same file
    }
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!canSubmit) {
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const { workflowId } = await startDeepAnalysis({
        jobUrl: jobUrl.trim(),
        sourceResume,
        companyName: companyName.trim(),
        jobTitle: jobTitle.trim(),
        linkedinUrl: linkedinUrl.trim(),
      });
      router.push(`/?wf=${encodeURIComponent(workflowId)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't start the tailoring run. Is the API running?");
      setSubmitting(false);
    }
  };

  const fieldClass =
    "w-full rounded-lg border border-[var(--line)] bg-[var(--surface)] px-3 py-2 text-sm text-[var(--ink)] outline-none transition focus:border-[var(--y-500)]";

  return (
    <main className="min-h-screen bg-[var(--bg)] px-5 py-12">
      <div className="mx-auto w-full max-w-2xl">
        <div className="mb-8 text-center">
          <p className="text-xs font-medium uppercase tracking-wide text-[var(--muted)]">
            Talent Promo
          </p>
          <h1 className="mt-2 text-3xl font-semibold text-[var(--ink)]">
            Tailor your resume for{" "}
            <em style={{ fontFamily: "Instrument Serif, Georgia, serif" }}>one role</em>
          </h1>
          <p className="mt-2 text-sm text-[var(--ink-3)]">
            Paste your resume and the job link. We research the role and draft tailored
            versions you can review side by side.
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="space-y-5 rounded-2xl border border-[var(--line)] bg-[var(--surface-tint)] p-6 shadow-[var(--sh-2)]"
        >
          <div>
            <div className="mb-1 flex items-center justify-between">
              <label className="block text-sm font-medium text-[var(--ink-2)]" htmlFor="resume">
                Your current resume <span className="text-[var(--red)]">*</span>
              </label>
              <label className="cursor-pointer text-xs font-medium text-[var(--y-700)] underline underline-offset-2 hover:text-[var(--ink)]">
                {uploading ? "Parsing…" : "Upload PDF/DOCX"}
                <input
                  type="file"
                  accept=".pdf,.docx,.txt"
                  className="hidden"
                  onChange={handleFileUpload}
                  disabled={uploading}
                />
              </label>
            </div>
            <textarea
              id="resume"
              value={sourceResume}
              onChange={(event) => setSourceResume(event.target.value)}
              placeholder="Paste your resume text here, or upload a file…"
              rows={12}
              className={`${fieldClass} resize-y font-mono`}
              required
            />
            <div className="mt-1 flex justify-end">
              <span className={`text-xs ${tooLong ? "text-[var(--red)]" : "text-[var(--muted)]"}`}>
                {sourceResume.length.toLocaleString()} / {MAX_RESUME_CHARS.toLocaleString()}
              </span>
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--ink-2)]" htmlFor="jobUrl">
              Target job posting URL <span className="text-[var(--red)]">*</span>
            </label>
            <input
              id="jobUrl"
              type="url"
              value={jobUrl}
              onChange={(event) => setJobUrl(event.target.value)}
              placeholder="https://…"
              className={fieldClass}
              required
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-sm font-medium text-[var(--ink-2)]" htmlFor="company">
                Company <span className="text-[var(--muted)]">(optional)</span>
              </label>
              <input
                id="company"
                value={companyName}
                onChange={(event) => setCompanyName(event.target.value)}
                className={fieldClass}
              />
            </div>
            <div>
              <label className="mb-1 block text-sm font-medium text-[var(--ink-2)]" htmlFor="title">
                Job title <span className="text-[var(--muted)]">(optional)</span>
              </label>
              <input
                id="title"
                value={jobTitle}
                onChange={(event) => setJobTitle(event.target.value)}
                className={fieldClass}
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-sm font-medium text-[var(--ink-2)]" htmlFor="linkedin">
              LinkedIn URL <span className="text-[var(--muted)]">(optional, improves research)</span>
            </label>
            <input
              id="linkedin"
              type="url"
              value={linkedinUrl}
              onChange={(event) => setLinkedinUrl(event.target.value)}
              placeholder="https://linkedin.com/in/…"
              className={fieldClass}
            />
          </div>

          {error ? (
            <p className="rounded-lg border border-[rgba(178,58,42,0.25)] bg-[rgba(178,58,42,0.07)] px-3 py-2 text-sm text-[var(--red)]">
              {error}
            </p>
          ) : null}

          <button
            type="submit"
            disabled={!canSubmit}
            className="inline-flex h-11 w-full items-center justify-center rounded-lg bg-[var(--y-500)] px-4 text-sm font-semibold text-[var(--ink)] shadow-[var(--sh-yellow)] transition hover:bg-[var(--y-400)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {submitting ? "Starting…" : "Tailor my resume"}
          </button>
        </form>
      </div>
    </main>
  );
}
