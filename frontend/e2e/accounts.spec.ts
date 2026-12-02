import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";

test("admin signs in and signs out", async ({ page }) => {
  const email = process.env.ATS_SMOKE_ADMIN_EMAIL;
  const password = process.env.ATS_SMOKE_ADMIN_PASSWORD;
  if (!email || !password) {
    throw new Error("Set ATS_SMOKE_ADMIN_EMAIL and ATS_SMOKE_ADMIN_PASSWORD before running the auth smoke test.");
  }
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Recruitment overview" })).toBeVisible();
  await page.getByRole("button", { name: "Administration" }).click();
  await expect(page.getByRole("heading", { name: "Add a user" })).toBeVisible();
  await page.getByRole("button", { name: "Job openings", exact: true }).click();
  await page.getByRole("button", { name: "New job" }).click();
  const title = "Browser pilot vacancy " + Date.now();
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page.getByLabel("Mandatory qualifications", { exact: true }).fill("Epic");
  await page.getByRole("button", { name: "Save job" }).click();
  await expect(page.getByRole("heading", { name: title })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Sourced" })).toBeVisible();
  const candidate = "Synthetic Browser Candidate";
  const buffer = execFileSync("python", ["-c", [
    "import sys",
    "from reportlab.pdfgen.canvas import Canvas",
    "pdf = Canvas(sys.stdout.buffer)",
    'pdf.drawString(60,750,"Synthetic Browser Candidate")',
    'pdf.drawString(60,720,sys.argv[1])',
    'pdf.drawString(60,690,"Clinical Pharmacist")',
    'pdf.drawString(60,660,"Inpatient Acute Care Epic")',
    "pdf.save()",
  ].join("\n"), "browser-" + Date.now() + "@example.test"]);
  await page.getByRole("button", { name: "Candidates", exact: true }).click();
  await page.getByLabel("Resume file").setInputFiles({
    name: "synthetic-browser.pdf", mimeType: "application/pdf", buffer,
  });
  await page.getByRole("button", { name: "Upload resume" }).click();
  await expect(page.getByRole("heading", { name: candidate })).toBeVisible();
  const resume = page.getByRole("article", {name: "Candidate resume"});
  await expect(resume.getByRole("heading", {name: candidate})).toBeVisible();
  await resume.getByText("Full extracted resume text").click();
  await expect(resume.locator("pre")).toContainText("Inpatient Acute Care Epic");
  await page.setViewportSize({width: 390, height: 844});
  const width = await resume.boundingBox();
  expect(width && width.x + width.width).toBeLessThanOrEqual(391);
  await page.setViewportSize({width: 1280, height: 800});
  await page.getByLabel("Job opening").selectOption({ label: title });
  await page.getByRole("button", { name: "Add to pipeline" }).click();
  await expect(page.getByText("Candidate added to the job.")).toBeVisible();
  await page.getByRole("button", { name: "Job openings", exact: true }).click();
  await page.getByRole("button", { name: title }).click();
  const sourced = page.locator(".stage").filter({ has: page.getByRole("heading", { name: "Sourced" }) });
  const contacted = page.locator(".stage").filter({ has: page.getByRole("heading", { name: "Contacted" }) });
  const handle = sourced.getByRole("button", { name: "Drag candidate" });
  await expect(handle).toBeVisible();
  const start = await handle.boundingBox();
  const end = await contacted.boundingBox();
  if (!start || !end) throw new Error("Could not locate the drag handle or destination stage");
  await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
  await page.mouse.down();
  await page.mouse.move(end.x + end.width / 2, end.y + end.height / 2, { steps: 15 });
  await page.mouse.up();
  await expect(contacted.getByRole("button", { name: candidate })).toBeVisible();

  await page.getByRole("button", { name: "Reports", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Recruitment reports" })).toBeVisible();
  await expect(page.getByRole("cell", { name: title })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
});
