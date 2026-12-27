// What a screen says must follow the student's latest answers, wherever they go next.
const assert = require("node:assert/strict");
const { run, url, addSkill, findMatches, openNotes, skillBox } = require("./helpers.cjs");

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  const button = (name) => page.getByRole("button", { name, exact: true });
  const visit = (hash) => page.evaluate((to) => (window.location.hash = to), hash);
  const focused = (selector) => page.locator(`${selector}:focus`).waitFor();

  // Notes alone are something to clear.
  await page.goto(url("#profile"));
  await openNotes(page, "Interests and goals");
  await page.locator("[name=goals]").fill("run a farm");
  await button("Clear this profile").click();
  await focused("[name=way]");
  assert.equal(await page.locator("[name=goals]").inputValue(), "");

  // Long skill names stay inside the page beside the form.
  await addSkill(page, "Management of Personnel Resources");
  await addSkill(page, "Judgment and Decision Making");
  for (const width of [1024, 1152, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert(
      await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
      "profile overflow " + width,
    );
  }
  await page.setViewportSize({ width: 1280, height: 900 });

  // "Not sure" is an answer. Only a skill with no answer was never mentioned.
  await addSkill(page, "Critical Thinking", "Not sure");
  await visit("#career/29-1141.00/skills");
  const unsure = page.locator('.standing-list li[data-id]').filter({ hasText: "Critical Thinking" });
  await unsure.getByText("You said you’re not sure.").waitFor({ state: "attached" });
  const stop = page.locator('.stops li[title="Critical Thinking"]');
  assert.match(await stop.innerText(), /You said you’re not sure/);
  assert.match(await page.locator('.stops li[title="Speaking"]').innerText(), /You haven’t told us/);
  await visit("#learning-plan/29-1141.00");
  const goal = page.locator('.goal-list label[title="Critical Thinking"]');
  await goal.waitFor({ state: "attached" });
  assert.match(await goal.textContent(), /You said you’re not sure/);

  // A finished route is offered again until the skills behind it change.
  await goal.locator("input").check();
  await button("Create my roadmap").click();
  await page.locator("#plan-title").waitFor();
  await visit("#learning-plan");
  const back = page.getByRole("link", { name: /Go back to your roadmap/ });
  await back.waitFor();
  await visit("#profile");
  await addSkill(page, "Writing");
  await visit("#learning-plan");
  await page.getByRole("heading", { name: "Plan what to learn" }).waitFor();
  assert.equal(await back.count(), 0);

  // Careers without ratings have nothing to answer, and one skill is singular.
  await visit("#career/55-1011.00/skills");
  await page.getByText(/nothing to compare/).waitFor();
  assert.equal(await page.getByText("Answer a few above").count(), 0);
  await visit("#career/47-2081.00/skills");
  await page.getByRole("heading", { name: "1 skill matters most in this work" }).waitFor();

  // Another view of the same career starts at its top, with the keyboard inside it.
  await page.setViewportSize({ width: 390, height: 844 });
  await visit("#career/29-1141.00");
  const compare = page.getByRole("link", { name: "Compare my skills" });
  await compare.scrollIntoViewIfNeeded();
  assert(await page.evaluate(() => scrollY > 300), "the link must be far down for this check");
  await compare.click();
  await page.locator("#standing-title").waitFor();
  assert.equal(await page.evaluate(() => scrollY), 0);
  assert.equal(await page.evaluate(() => document.activeElement === document.body), false);
  await page.setViewportSize({ width: 1280, height: 900 });

  // More skills than the diagram can draw are still all read out.
  await visit("#profile");
  await skillBox(page).waitFor();
  for (const skill of [
    "Mathematics",
    "Speaking",
    "Reading Comprehension",
    "Active Listening",
    "Programming",
    "Science",
    "Monitoring",
    "Coordination",
    "Instructing",
  ])
    await addSkill(page, skill);
  await findMatches(page);
  const first = page.locator(".match-list > li").first();
  const label = first.locator(".match-row > .sr-only");
  const pattern = /^Uses (\d+) of your skills:/;
  try {
    await label.filter({ hasText: pattern }).waitFor({ state: "attached", timeout: 5000 });
  } catch (error) {
    const actual = await label.allTextContents();
    throw new Error(`Expected a skill count on the first match, saw ${JSON.stringify(actual)}`, {
      cause: error,
    });
  }
  const read = await label.textContent();
  const match = pattern.exec(read);
  assert(match, `Unexpected skill label: ${JSON.stringify(read)}`);
  const said = Number(match[1]);
  assert(said > (await first.locator(".tracks [data-on]").count()), read);

  // Filters outlast a look at one career, and the next ranking starts without them.
  const family = page.getByLabel("Career family");
  const value = await family.locator("option").nth(1).getAttribute("value");
  await family.selectOption(value);
  await page.getByRole("link", { name: "View career" }).click();
  await page.getByRole("heading", { name: "What you’d do" }).waitFor();
  await visit("#results");
  await family.waitFor();
  assert.equal(await family.inputValue(), value);
  await visit("#profile");
  await addSkill(page, "Persuasion");
  await findMatches(page);
  if (await family.count()) assert.equal(await family.inputValue(), "");

  // A button that removes itself hands the keyboard on.
  await page.locator(".compare-check input").first().check();
  await page.locator(".compare-bar").getByRole("button", { name: "Clear" }).press("Enter");
  await focused(".compare-check input");
  assert.deepEqual(errors, []);
  console.log("answers, plans, filters, focus and layout follow the student");
});
