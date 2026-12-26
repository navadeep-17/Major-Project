// Production build with the reviewed catalogue, local embeddings and evidence index.
const assert = require("node:assert/strict");
const {
  profiles,
} = require("../../evaluation/fixtures/professor_profiles.json");
const {
  run,
  url,
  fits,
  hold,
  skillBox,
  suggestions,
  addSkill,
  openNotes,
  findMatches,
} = require("./helpers.cjs");

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  page.on("request", (r) => {
    if (
      r.url().endsWith("/recommendations/explain") ||
      !r.url().startsWith("http://127.0.0.1:") ||
      (r.url().includes("/account/") && r.method() === "POST")
    )
      errors.push("unexpected private or provider request " + r.url());
  });

  // Home, then browsing without a profile.
  await page.goto(url());
  await page
    .getByRole("heading", { name: "Start with one thing you can do" })
    .waitFor();
  await fits(page, "home");
  await page.getByRole("link", { name: "Browse all careers" }).click();
  await page.locator("main:focus").waitFor();
  await page.locator("#career-query").fill("27-1013.00");
  await page.getByRole("button", { name: "Search" }).click();
  await page.locator('.career-list a[href*="27-1013.00"]').click();
  await page.getByRole("heading", { name: "What you’d do" }).waitFor();
  await page.locator(".source-note").getByText(/United\s+States/).waitFor();
  await fits(page, "career");
  await page.getByRole("link", { name: "Source records" }).click();
  await page.locator("summary", { hasText: "Essential skills" }).press("Enter");
  await page.locator(".observations").getByText(/Skills\.txt, row/).first().waitFor();
  await fits(page, "source records");
  await page.locator(".career-head .back").click();
  await page.locator('.career-list a[href*="27-1013.00"]').waitFor();
  assert.equal(await page.locator("#career-query").inputValue(), "27-1013.00");
  assert.equal(await page.locator(".career-head, .evidence").count(), 0);
  await page.goto(url("#career?q=zzzzzz"));
  await page.getByRole("heading", { name: "No careers found" }).waitFor();
  await page.goto(url("#career/99-9999.00"));
  await page.getByRole("heading", { name: "This career didn’t load" }).waitFor();
  assert.equal(await page.getByRole("button", { name: "Try again" }).count(), 0);
  await page.goto(url("#results"));
  await page.getByRole("heading", { name: "No matches yet" }).waitFor();
  await page.goto(url("#not-a-page"));
  await page.getByRole("heading", { name: "Page not found" }).waitFor();

  for (const id of ["commerce", "engineering", "health"]) {
    await page.goto(url());
    await page.reload();
    await page.getByRole("link", { name: "Get ideas for skills to add" }).click();
    await page.locator("main:focus").waitFor();
    const { profile } = profiles.find((p) => p.id === id);
    const fill = (k, v) => page.locator(`[name=${k}]`).fill(v);
    // Background is optional, closed, and never in the way of the first skill.
    assert.equal(await page.locator(".background details[open]").count(), 0);
    assert(await skillBox(page).isVisible());
    const submit = page.getByRole("button", { name: "See my matches" });
    assert(await submit.isDisabled());
    await openNotes(page, "Education");
    await fill("level", profile.education.level);
    await fill("field_of_study", profile.education.field_of_study);
    await fill("subjects", profile.subjects.join(", "));
    await openNotes(page, "Interests and goals");
    await fill("interests", profile.interests.join(", "));
    const skill = {
      commerce: "Mathematics",
      engineering: "Programming",
      health: "Active Listening",
    }[id];
    await addSkill(page, skill);
    assert.deepEqual(
      await page
        .locator("[data-group=has_skill] [data-skill]")
        .evaluateAll((all) => all.map((el) => el.dataset.skill)),
      [skill],
    );
    if (id === "commerce") await fits(page, "profile");
    await findMatches(page);
    assert.equal(await page.locator(".match-list > li").count(), 8);
    await page.locator(".strength").waitFor();
    await fits(page, "matches");
    if (id === "commerce") {
      // A question is only an offer: nothing is ticked, and only a tick adds a skill.
      const asked = page.locator(".questions input");
      assert.equal(await asked.count(), 4);
      assert.equal(await page.locator(".questions input:checked").count(), 0);
      const add = page.locator(".questions button");
      assert(await add.isDisabled());
      await asked.first().check();
      await add.click();
      // One step: the same page refreshes, and the keyboard isn't lost with the button.
      await page.locator(".strength").getByText("These matches use 2 skills").waitFor();
      await page.locator(".match-list > li").nth(7).waitFor();
      await page.locator("main:focus").waitFor();
      // The careers must start on the first screen, below the questions.
      const top = await page.locator(".match-list > li").first().evaluate((el) => el.getBoundingClientRect().top);
      assert(top < 800, `first career starts at ${top}`);
    }
    const detail = page.locator(".match-detail");
    // Nothing on a match reads as a percentage or names the ranking method.
    assert.doesNotMatch(
      await page.locator(".matches").innerText(),
      /%|cc-sk|score of \d/i,
    );
    if (id === "health") {
      // The first explanation is written on this server. Asking Google is separate.
      await detail.getByText("Read why this career came up").click();
      await detail.locator(".claims li").first().waitFor();
      await detail.locator(".claims summary").first().click();
      await detail.locator(".claims .evidence-id").first().waitFor();
      assert(await detail.getByText("Have Google Gemini").isVisible());
      await detail.getByText("Search what O*NET says").click();
      await detail.getByRole("button", { name: "Find passages" }).click();
      await detail.locator(".passage summary").first().click({ timeout: 90000 });
      await detail.locator(".passage .evidence-id").first().waitFor();
      await fits(page, "evidence");
      await detail.getByRole("link", { name: "Compare my skills" }).click();
      await page.locator(".tally").waitFor();
      assert.equal(await page.locator(".tally dd").count(), 3);
      await page.getByText(/not\s+counted as missing/).waitFor();
      await fits(page, "skill comparison");
      // A "not yet" here moves the keyboard to the next skill and leaves the matches alone.
      await page.getByRole("button", { name: "Not yet" }).first().click();
      await page.locator(".tally [data-status=does_not_have_skill] dd", { hasText: /^1$/ }).waitFor();
      await page.locator(".standing .answers button:focus").waitFor();
      await page.locator(".career-head .back").click();
      await page.locator(".match-list > li").first().waitFor();
      // Three careers side by side, the most a student can pick.
      const boxes = page.locator(".compare-check input");
      await boxes.nth(0).check();
      await boxes.nth(1).check();
      await boxes.nth(2).check();
      // The floating bar must not cover the last link in the open match.
      await page
        .getByRole("link", { name: "See the calculation behind this match" })
        .click({ trial: true });
      await page.getByRole("link", { name: "Compare them" }).click();
      await page.locator("table.compare thead a").nth(2).waitFor();
      await fits(page, "side by side");
      await page.locator(".back").click();
    }
    // Editing anything the ranking uses hides the old list.
    await page.getByRole("link", { name: "Edit my profile" }).click();
    await openNotes(page, "Interests and goals");
    await fill("interests", "");
    await page.getByRole("link", { name: "Matches", exact: true }).click();
    await page
      .getByRole("heading", { name: "Your profile has changed" })
      .waitFor();
    assert.equal(await page.locator(".match-list").count(), 0);
    console.log(id, "passed");
  }

  // Picking a suggestion is not the same as having the skill.
  await page.goto(url());
  await page.reload();
  await page.goto(url("#profile"));
  // A slow lookup never opens a question, or takes the keyboard, while the student types.
  const lookups = "**/skills/normalize*";
  const found = await hold(page, lookups);
  await page.getByRole("button", { name: "I code" }).click();
  await skillBox(page).pressSequentially("public");
  found();
  await page.waitForTimeout(500);
  assert.equal(await page.locator(".confirm-skill").count(), 0);
  assert(await skillBox(page).evaluate((el) => el === document.activeElement));
  // A lookup that failed says so, and doesn't claim the skill is unknown.
  await page.route(lookups, (route) => route.abort());
  await skillBox(page).fill("Writing");
  await page.getByText("Suggestions aren’t working right now").waitFor();
  await page.unroute(lookups);
  await skillBox(page).press("Enter");
  await suggestions(page).first().click();
  await page.locator(".confirm-skill").waitFor();
  assert.equal(await page.locator("[data-skill]").count(), 0);
  await skillBox(page).fill("Design");
  await page.locator(".confirm-skill").waitFor({ state: "detached" });
  await skillBox(page).fill("   ");
  await skillBox(page).press("Enter");
  await page.waitForTimeout(300);
  assert.equal(await page.locator(".confirm-skill, [data-skill]").count(), 0);
  assert(await page.getByRole("button", { name: "See my matches" }).isDisabled());
  // "Not yet" and "Not sure" are kept but can't start a search on their own.
  await addSkill(page, "Writing", "Not yet");
  await addSkill(page, "Speaking", "Not sure");
  assert.equal(await page.locator("[data-group=does_not_have_skill] [data-skill]").count(), 1);
  assert.equal(await page.locator("[data-group=unknown] [data-skill]").count(), 1);
  assert(await page.getByRole("button", { name: "See my matches" }).isDisabled());
  // The keyboard alone is enough.
  await skillBox(page).fill("Mathematics");
  await suggestions(page).first().waitFor();
  await skillBox(page).press("Enter");
  await page.locator(".confirm-skill button:focus").press("Enter");
  await page.locator("[data-group=has_skill] [data-skill=Mathematics]").waitFor();
  // Opening another page while the answers are checked is respected.
  const checked = await hold(page, "**/profiles/validate");
  const ranking = page.waitForResponse("**/recommendations/skills");
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.getByRole("link", { name: "Careers", exact: true }).click();
  checked();
  await ranking;
  assert(page.url().endsWith("#career"));
  // A family narrows the list, and its next page stays inside it.
  await page.locator(".families").getByRole("link", { name: /^Legal/ }).click();
  await page.getByText(/careers in Legal, A to Z/).waitFor();
  await fits(page, "browse a family");
  await page.locator(".families").getByRole("link", { name: /^All families/ }).click();
  await page.getByText(/careers, A to Z/).waitFor();
  // The next page of careers starts at its top.
  await page.getByText("Next", { exact: true }).click();
  await page.locator("main:focus").waitFor();
  assert.equal(await page.evaluate(() => scrollY), 0);
  await page.goto(url("#profile"));
  // Words typed but never added are pointed out once.
  await skillBox(page).fill("Photography");
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.locator(".find [role=alert]").waitFor();
  await skillBox(page).fill("");
  // A rejected profile says what to fix and takes focus there.
  await openNotes(page, "Interests and goals");
  await page.locator("[name=interests]").fill("x".repeat(130));
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.locator(".profile-error h2:focus").waitFor();
  await page.locator(".profile-error").getByText(/under 120 characters/).waitFor();
  assert.equal(await page.locator(".match-list").count(), 0);
  // A failed service keeps the profile and offers another try.
  await page.locator("[name=interests]").fill("");
  await page.route("**/recommendations/skills", (route) => route.abort());
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.getByText("Your matches didn’t load").waitFor();
  await page.unroute("**/recommendations/skills");
  await page.getByRole("button", { name: "Try again" }).click();
  await page.locator(".match-list > li").first().waitFor();
  // An interest that is one of O*NET's own changes the order, so the old list is hidden.
  await page.goto(url("#profile"));
  await openNotes(page, "Interests and goals");
  await page.locator("[name=interests]").fill("Artistic");
  await page.getByRole("link", { name: "Matches", exact: true }).click();
  await page.getByRole("heading", { name: "Your profile has changed" }).waitFor();
  assert.deepEqual(errors, []);
  console.log("confirmation, keyboard, validation and recovery passed");
});
