import { expect, test } from "@playwright/test";

// The /start intake screen collects a resume + job URL, kicks off /deep-analyze, and
// navigates to the run. Backend mocked via page.route.

test("intake submits and navigates to the new run", async ({ page }) => {
  await page.route("**/api/research-agent/deep-analyze", (route) =>
    route.fulfill({
      json: {
        request_id: "r",
        workflow_id: "wf-new",
        job_url: "https://example.com/job",
        company_name: "",
        job_title: "",
        status: "running",
      },
    }),
  );
  // After navigation the diff page polls; keep it in a harmless running state.
  await page.route("**/api/research-agent/deep-result/**", (route) =>
    route.fulfill({ json: { workflow_id: "wf-new", status: "running" } }),
  );
  await page.route("**/resume/review-feedback/threads**", (route) => route.fulfill({ json: [] }));

  await page.goto("/start");
  await page.getByLabel(/Your current resume/).fill("MY RESUME TEXT");
  await page.getByLabel(/Target job posting URL/).fill("https://example.com/job");
  await page.getByRole("button", { name: "Tailor my resume" }).click();

  await expect(page).toHaveURL(/\?wf=wf-new/);
});

test("submit stays disabled until resume + job URL are provided", async ({ page }) => {
  await page.goto("/start");
  const submit = page.getByRole("button", { name: "Tailor my resume" });
  await expect(submit).toBeDisabled();

  await page.getByLabel(/Your current resume/).fill("MY RESUME TEXT");
  await expect(submit).toBeDisabled(); // job URL still missing

  await page.getByLabel(/Target job posting URL/).fill("https://example.com/job");
  await expect(submit).toBeEnabled();
});
