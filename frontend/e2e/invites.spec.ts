import { expect, test } from "@playwright/test";

test("invited recruiter sets a private password and signs in", async ({page, browser}) => {
  const adminEmail = process.env.ATS_SMOKE_ADMIN_EMAIL;
  const adminPassword = process.env.ATS_SMOKE_ADMIN_PASSWORD;
  if (!adminEmail || !adminPassword) throw new Error("Configure a disposable ATS smoke database.");
  await page.goto("/");
  await page.getByLabel("Email", {exact:true}).fill(adminEmail);
  await page.getByLabel("Password", {exact:true}).fill(adminPassword);
  await page.getByRole("button", {name:"Sign in", exact:true}).click();
  await page.getByRole("button",{name:"Administration"}).click();
  const email = "invite-" + Date.now() + "@example.test";
  await page.getByLabel("Email",{exact:true}).fill(email);
  await page.getByRole("button",{name:"Create invitation"}).click();
  const link = await page.getByLabel("Invitation link").inputValue();
  const teammate = await browser.newContext();
  try {
    const recipient = await teammate.newPage();
    await recipient.goto(link);
    await recipient.getByLabel("New password",{exact:true}).fill("a synthetic recruiter passphrase");
    await recipient.getByRole("button",{name:"Set a new password"}).click();
    await recipient.getByLabel("Email",{exact:true}).fill(email);
    await recipient.getByLabel("Password",{exact:true}).fill("a synthetic recruiter passphrase");
    await recipient.getByRole("button",{name:"Sign in",exact:true}).click();
    await expect(recipient.getByRole("heading",{name:"Recruitment overview"})).toBeVisible();
    await expect(recipient.getByRole("button",{name:"Administration"})).toHaveCount(0);
  } finally {await teammate.close();}
});
