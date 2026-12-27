// Run against isolated loopback servers with a disposable PROFILE_DB_PATH, as local.py does.
const assert = require("node:assert/strict");
const { randomUUID } = require("node:crypto");
const {
  run,
  url,
  fits,
  skillBox,
  addSkill,
  openNotes,
  findMatches,
} = require("./helpers.cjs");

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

  const plan = async (goal) => {
    // Any one goal is enough for a plan.
    await page.locator(".goal-list").first().waitFor();
    for (const box of await page.locator(".goals input:checked").all())
      await box.uncheck();
    await page
      .locator(".goals label:visible")
      .filter({ hasText: goal })
      .first()
      .getByRole("checkbox")
      .check();
    await button("Create my roadmap").click();
    await save("Save roadmap");
  };

  // Signing in on one tab reaches the other, and costs it none of its work.
  await go("dashboard");
  const other = await context.newPage();
  await other.goto(url("#profile"));
  await addSkill(other, "Writing");
  const signedOut = other.getByRole("button", {
    name: "Create a student account",
  });
  await button("Create a student account").click();
  await login("Create account");
  await other.getByRole("link", { name: /Turn on saving to save my profile/ }).waitFor();
  assert.equal(await other.locator("[data-skill=Writing]").count(), 1);
  await other.goto(url("#dashboard"));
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
  // The message is about what was saved, not what has changed since.
  await page.locator("[name=goals]").fill("run a farm");
  assert.equal(await page.getByText("Saved to your account.").count(), 0);
  await save("Save my profile");
  // The account holds one version. Undoing a saved change is itself something to save.
  await page.locator("[name=goals]").fill("run a large farm");
  await save("Save my profile");
  await page.locator("[name=goals]").fill("run a farm");
  assert.equal(await page.getByText("Saved to your account.").count(), 0);
  await save("Save my profile");
  // Exercise real form limits without modifying the saved account. Only the profile
  // size and the offered questions are fixtures. The server still ranks both requests.
  const limits = await context.newPage();
  await limits.route("**/account/dashboard", async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    while (data.profile.skills.length < 49) {
      data.profile.skills.push({
        name: "Note " + data.profile.skills.length, possession: "unknown",
        proficiency: "unknown", source: "self_reported",
      });
    }
    data.profile.contexts = Array.from({ length: 15 }, (_, i) => ({
      role: "subject", key: "fixture-" + i, name: "Topic " + i, confirmed: true,
    }));
    await route.fulfill({ response, json: data });
  });
  const requests = [];
  await limits.route("**/recommendations/skills", async (route) => {
    requests.push(route.request().postDataJSON());
    const response = await route.fetch();
    const data = await response.json();
    data.profile_strength.questions = [
      { kind: "skill", key: "2.A.1.d", name: "Speaking" },
      { kind: "skill", key: "2.A.1.e", name: "Mathematics" },
      { kind: "activity", key: "fixture-a", name: "Activity A" },
      { kind: "activity", key: "fixture-b", name: "Activity B" },
    ];
    await route.fulfill({ response, json: data });
  });
  await limits.goto(url("#dashboard"));
  await limits.getByRole("button", { name: "View and edit profile" }).click();
  await findMatches(limits);
  const boxes = limits.locator(".questions input");
  assert.equal(await boxes.count(), 4);
  const [skillA, skillB, activityA, activityB] = await boxes.all();
  await skillA.check();
  assert(await skillB.isDisabled());
  assert(await activityA.isEnabled());
  await skillA.uncheck();
  await skillB.check();
  await activityA.check();
  assert(await activityB.isDisabled());
  assert(await skillB.isEnabled());
  await limits.locator(".questions button").click();
  await limits.getByText("No room for more skills.", { exact: false }).waitFor();
  assert.equal(await limits.locator(".questions input:disabled").count(), 4);
  assert(await limits.locator(".questions button").isDisabled());
  assert.equal(requests.length, 2);
  const [before, after] = requests;
  assert.equal(after.skills.length, 50);
  assert.equal(after.contexts.length, 16);
  assert.deepEqual(after.skills.slice(0, 49), before.skills);
  assert.deepEqual(after.contexts.slice(0, 15), before.contexts);
  assert.equal(after.skills.at(-1).name, "Mathematics");
  assert.equal(after.contexts.at(-1).key, "fixture-a");
  await limits.close();
  console.log("follow-up limits and mixed answers preserved");

  await findMatches(page);
  await save("Save this match");
  await save("Bookmark career");
  await page.getByRole("link", { name: "Plan learning" }).click();
  await plan("Writing");
  // A plan made only of practice has no steps to count. It is still there after a look elsewhere.
  await go("learning-plan/27-3043.00");
  await page.getByText("Skills that matter less here").click();
  await plan("Repairing");
  await go("profile");
  await skillBox(page).waitFor();
  await go("learning-plan/27-3043.00");
  await page.locator("#plan-title").waitFor();
  console.log("saved profile, match, bookmark and plan");

  await go("dashboard");
  await wait(/steps? completed/);
  assert.equal(await page.getByText("0 of 0").count(), 0);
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
  await page.clock.install();
  await button("Sign out").click();
  await signedOut.waitFor();
  await other.close();
  await login("Sign in");
  await wait(done);
  await wait(/1 goal reached/);
  await wait("Your rating of this plan: 4 out of 5");
  console.log("verified progress, profile edit, feedback and responsive layout");

  // A session that ends keeps the student's work and says so.
  await button("View and edit profile").click();
  await addSkill(page, "Speaking");
  await context.clearCookies();
  await button("Save my profile").click();
  await wait(/Your answers are still here/);
  assert.equal(await page.locator("[data-skill=Speaking]").count(), 1);
  // Half an hour away hides everything from the account until the same student is back.
  await page.clock.fastForward("31:00");
  await wait(/We hid your answers/);
  assert.equal(await page.locator("[data-skill]").count(), 0);
  await page.getByRole("link", { name: "Sign in", exact: true }).click();
  await login("Sign in");
  await wait(done);
  await go("profile");
  await page.locator("[data-skill=Speaking]").waitFor();
  // Work goes on for longer than that without an account request.
  for (let i = 0; i < 4; i++) {
    await page.clock.fastForward("10:00");
    await skillBox(page).press("End");
  }
  assert.equal(await page.locator("[data-skill=Speaking]").count(), 1);
  // A full list says so, and the comparison still works.
  await page.route(
    "**/account/dashboard",
    async (route) => {
      const response = await route.fetch();
      const json = await response.json();
      const [skill] = json.profile.skills;
      json.profile.skills = Array.from({ length: 50 }, (_, i) => ({
        ...skill,
        name: "Note " + i,
        canonical_element_id: null,
      }));
      await route.fulfill({ response, json });
    },
    { times: 1 },
  );
  await go("dashboard");
  await button("View and edit profile").click();
  await go("career/27-3043.00/skills");
  await button("I have this").click();
  await wait(/Your list is full at 50 skills/);
  assert.equal(await page.locator(".tally").count(), 1);
  // No answer about the account isn't the same as being signed out.
  await page.route("**/account/session", (route) => route.abort());
  await go("dashboard");
  await page.reload();
  await page.getByRole("heading", { name: "We can’t reach your account" }).waitFor();
  await page.unroute("**/account/session");
  await button("Try again").click();
  await page.getByRole("heading", { name: username }).waitFor();
  console.log("ended session, half an hour away, full list and unreachable account passed");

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
