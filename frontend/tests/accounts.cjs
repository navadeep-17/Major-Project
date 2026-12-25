// Run against isolated loopback servers with a disposable PROFILE_DB_PATH. See docs/accounts.md.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const { run, url, fits, addSkill, openNotes, findMatches } = require("./helpers.cjs");

run(async (browser) => {
  const context = await browser.newContext({
    viewport: { width: 1280, height: 900 },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  const username = "e2e_" + randomUUID();
  const pass = randomUUID();
  const go = (hash) => page.goto(url("#" + hash));
  const button = (name) =>
    page.getByRole("button", { name, exact: true }).first();
  const wait = (text) => page.getByText(text).first().waitFor();
  const login = async (action) => {
    await page.locator("input[name=username]").fill(username);
    await page.locator("input[name=password]").first().fill(pass);
    await button(action).click();
  };
  const save = async (name) => {
    await button(name).click();
    await page
      .locator(".save")
      .filter({ hasText: name })
      .getByText("Saved to your account.")
      .waitFor();
  };

  // Signing in on one tab reaches the other.
  await go("dashboard");
  const other = await context.newPage();
  await other.goto(url("#dashboard"));
  const signedOut = other.getByRole("button", {
    name: "Create a student account",
  });
  await signedOut.waitFor();
  await button("Create a student account").click();
  await login("Create account");
  await other.getByRole("heading", { name: username }).waitFor();

  // An account alone stores nothing about the student. Saving is a separate choice.
  await page.getByRole("heading", { name: "Choose what to keep" }).waitFor();
  await go("profile");
  await page.getByRole("link", { name: /Turn on saving to save my profile/ }).click();
  await page.locator("input[name=storage]").check();
  await button("Turn on saving").click();
  await page.getByRole("heading", { name: "Student profile" }).waitFor();

  await go("profile");
  await openNotes(page, "Interests and goals");
  await page.locator("[name=interests]").fill("agriculture");
  await addSkill(page, "Writing", "Not yet");
  await addSkill(page, "Active Listening");
  await save("Save my profile");
  await findMatches(page);
  await save("Save this match");
  await save("Bookmark career");
  await page.getByRole("link", { name: "Plan learning" }).click();
  // Any one goal is enough for a plan.
  await page.locator(".goal-list").first().waitFor();
  for (const box of await page.locator(".goals input:checked").all())
    await box.uncheck();
  await page
    .locator(".goals label:visible")
    .filter({ hasText: "Writing" })
    .getByRole("checkbox")
    .check();
  await button("Create my roadmap").click();
  await save("Save roadmap");
  console.log("saved profile, match, bookmark and plan");

  await go("dashboard");
  await page.getByText("What linked you to this career").click();
  await wait(/Catalogue generation/);
  await button("Remove bookmark").waitFor();
  const activity = page.locator(".activity");
  const total = await activity.count();
  await activity.locator("select").first().selectOption("completed");
  const done = new RegExp(`1 of ${total} steps? completed`);
  await wait(done);
  await activity.locator("input").first().click();
  await wait(/1 goal reached/);
  const feedback = page.locator(".feedback").first();
  await feedback.locator("summary").click();
  await feedback.locator("select[name=rating]").selectOption("4");
  await feedback.locator("[name=consent]").check();
  await button("Send feedback").click();
  await wait("Feedback saved.");
  await fits(page, "account");

  await button("View and edit profile").click();
  await openNotes(page, "Interests and goals");
  assert.equal(
    await page.locator("[name=interests]").inputValue(),
    "agriculture",
  );
  assert.equal(await page.locator("[data-group=does_not_have_skill] [data-skill=Writing]").count(), 1);
  // A new unsaved exploration must not replace the stored agriculture profile.
  await openNotes(page, "Education");
  await page.locator("[name=field_of_study]").fill("Commerce");
  await page.locator("[name=interests]").fill("accounting, finance");
  await findMatches(page);
  await go("dashboard");
  await page
    .locator(".facts div")
    .filter({ hasText: "Interests" })
    .getByText("agriculture", { exact: true })
    .waitFor();
  await button("Sign out").click();
  await signedOut.waitFor();
  await other.close();
  await login("Sign in");
  await wait(done);
  await wait(/1 goal reached/);
  await wait("Your rating of this plan: 4 out of 5");
  console.log("verified progress, profile edit, feedback and responsive layout");

  await page.getByText("Privacy and deletion").click();
  await button("Withdraw and delete feedback").click();
  await wait("Your account is updated.");
  assert.equal(await page.getByText(/Your rating of/).count(), 0);
  await button("Turn off saving and delete my data").click();
  await page.getByRole("heading", { name: "Choose what to keep" }).waitFor();
  await page.getByText("Privacy and deletion").click();
  await page.locator("input[name=password]").fill(pass);
  await button("Delete account and data").click();
  await button("Create a student account").waitFor();
  assert.deepEqual(errors, []);
  console.log("withdrawal and deletion passed");
});
