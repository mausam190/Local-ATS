import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";

test("Search preserves Boolean conditions on the three resume fixtures", async ({ page, baseURL }) => {
  const email = process.env.ATS_SMOKE_ADMIN_EMAIL;
  const password = process.env.ATS_SMOKE_ADMIN_PASSWORD;
  if (!email || !password || !baseURL) throw new Error("Configure a disposable ATS smoke database.");
  await page.goto("/");
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "Candidates", exact: true }).click();

  for (const [name, terms] of [
    ["Alpha", "LPN, Epic, acute care"], ["Bravo", "Licensed Vocational Nurse\nLVN, Cerner, acute care"],
    ["Charlie", "Pharmacist\nPharmacist, Epic, retail"], ["Delta", "Accountant\nretail"],
  ]) {
    const buffer = execFileSync("python", ["-c", [
      "import sys, io", "from docx import Document", "doc = Document()",
      "for line in sys.argv[1:]: doc.add_paragraph(line)", "buffer = io.BytesIO()", "doc.save(buffer)", "sys.stdout.buffer.write(buffer.getvalue())",
    ].join("\n"), "Applicant " + name, name + "@boolean.example.test", "Booleanville, TX", ...terms.split("\n")]);
    const res = await page.request.post("/api/candidates/upload", {
      headers: { Origin: new URL(baseURL).origin },
      multipart: { file: { name: name + ".docx", mimeType: "application/octet-stream", buffer } },
    });
    expect(res.status(), await res.text()).toBe(201);
  }
  await page.getByText("Advanced filters", {exact:true}).click();
  await page.getByLabel("City", {exact:true}).fill("Booleanville");
  let interpreted = 0;
  page.on("request", r => { if (r.url().includes("/searches/interpret")) interpreted++; });
  const cases: [string, string[] | null][] = [
    ["Epic", ["Alpha", "Charlie"]], ["(LPN OR LVN) AND Epic", ["Alpha"]],
    ['"acute care" AND NOT Epic', ["Bravo"]], ['Pharmacist AND "acute care"', []], ["(Epic", null],
  ];
  for (const [query, expected] of cases) {
    const input = page.getByLabel("Candidate search");
    await input.fill(query);
    const pending = page.waitForResponse(r => {
      const url = new URL(r.url());
      return url.pathname === "/api/candidates" && url.searchParams.get("q") === query;
    });
    await input.locator("..").getByRole("button", { name: "Search", exact: true }).click();
    const response = await pending;
    if (expected === null) {
      expect(response.status()).toBe(422);
      await expect(page.getByRole("alert")).toHaveText("Close the opening parenthesis.");
      continue;
    }
    const names = expected.map(n => "Applicant " + n);
    const data = await response.json();
    expect(data.items.map((c: {name:string}) => c.name).sort()).toEqual(names);
    const rows = page.locator("tbody tr td:first-child");
    await expect(rows).toHaveCount(names.length);
    if (!names.length) await expect(page.getByText("No candidates match this search.")).toBeVisible();
    else await expect.poll(async () => (await rows.allTextContents()).sort()).toEqual(names);
  }
  await page.getByLabel("Industry", {exact:true}).fill("Healthcare");
  const search = page.getByLabel("Candidate search");
  await search.fill('"acute care" OR retail');
  await search.locator("..").getByRole("button", {name:"Search",exact:true}).click();
  const rows = page.locator("tbody tr");
  await expect(rows).toHaveCount(3);
  await expect.poll(async () => (await rows.locator("td:first-child").allTextContents()).sort())
    .toEqual(["Applicant Alpha","Applicant Bravo","Applicant Charlie"]);
  for (const [name, profession] of [["Alpha","Needs review"],["Bravo","Licensed Vocational Nurse"]]) {
    const row = rows.filter({has:page.getByRole("button",{name:"Applicant "+name,exact:true})});
    await expect(row.locator("td").nth(1)).toHaveText("Healthcare");
    await expect(row.locator("td").nth(2)).toHaveText(profession);
  }
  await page.getByRole("button",{name:"Applicant Alpha",exact:true}).click();
  await expect(page.getByText(/Healthcare .* Needs review/)).toBeVisible();
  await expect(page.getByText(/Industry source: Resume terminology/)).toBeVisible();
  expect(interpreted).toBe(0);
});
