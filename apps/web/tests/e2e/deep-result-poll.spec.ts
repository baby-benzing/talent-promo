import { expect, test } from "@playwright/test";

// The diff page (/?wf=<id>) polls the deep-research backend and renders the generated
// resume versions. These specs mock the backend via page.route so no live stack is needed.

test("renders generated resume versions once a run completes", async ({ page }) => {
  let calls = 0;
  await page.route("**/api/research-agent/deep-result/**", async (route) => {
    calls += 1;
    if (calls === 1) {
      await route.fulfill({ json: { workflow_id: "wf1", status: "running" } });
    } else {
      await route.fulfill({
        json: {
          workflow_id: "wf1",
          status: "completed",
          versions: [
            { id: "original", label: "Original", summary: "src", text: "OLD RESUME LINE" },
            { id: "v1", label: "Balanced", summary: "tailored", text: "NEW TAILORED LINE" },
          ],
          drafts: { original: "OLD RESUME LINE", v1: "NEW TAILORED LINE" },
        },
      });
    }
  });
  await page.route("**/resume/review-feedback/threads**", (route) => route.fulfill({ json: [] }));

  await page.goto("/?wf=wf1");

  // Loading overlay first, then the generated content appears in the diff.
  await expect(page.getByText("Tailoring your resume")).toBeVisible();
  await expect(page.getByText("NEW TAILORED LINE").first()).toBeVisible({ timeout: 15000 });
});

test("shows a failure state (not demo data) when the run fails", async ({ page }) => {
  await page.route("**/api/research-agent/deep-result/**", (route) =>
    route.fulfill({ json: { workflow_id: "wf2", status: "failed", error: "research bombed" } }),
  );
  await page.route("**/resume/review-feedback/threads**", (route) => route.fulfill({ json: [] }));

  await page.goto("/?wf=wf2");

  await expect(page.getByText("finish that run")).toBeVisible();
  await expect(page.getByText("research bombed")).toBeVisible();
});
