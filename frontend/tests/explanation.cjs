// The optional Gemini text, with every provider answer faked in the browser. Nothing leaves it.
const assert = require("node:assert/strict");
const { run, url, fits, addSkill, findMatches } = require("./helpers.cjs");

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  let answer;
  const asked = [];
  await page.route("**/recommendations/explain", async (route) => {
    asked.push(route.request().postDataJSON());
    const [status, json] = answer;
    if (!status) return route.abort();
    await route.fulfill({
      status,
      json,
      headers: { "access-control-allow-origin": url().slice(0, -1) },
    });
  });

  await page.goto(url("#profile"));
  await addSkill(page, "Active Listening");
  await addSkill(page, "Writing", "Not yet");
  await findMatches(page);
  // A chosen career stays on screen at phone width.
  await page.locator(".match-list h3 a").first().click();
  const detail = page.locator(".match-detail");
  const reply = page.waitForResponse("**/recommendations/explain/local");
  await detail.getByText("Read why this career came up").click();
  const local = await (await reply).json();
  const claims = detail.locator(".claims > li");
  await claims.first().waitFor();
  const count = await claims.count();
  const before = await detail.locator(".explanation").innerText();

  // The student sees which of their entries would be named, and nothing goes without consent.
  await detail.getByText("Have Google Gemini write a summary").click();
  const sent = local.claims.filter((c) => c.can_send && c.student);
  assert(sent.length > 0);
  const preview = await detail.locator(".sent").innerText();
  for (const claim of sent) assert(preview.includes(claim.quote), claim.quote);
  const ask = detail.getByRole("button", { name: "Ask Gemini" });
  assert(await ask.isDisabled());
  assert.equal(asked.length, 0);

  const request = async () => {
    await detail.getByLabel(/I am 18 or older/).check();
    await ask.click();
  };
  const invalid = { code: "invalid", message: "The explanation could not be verified and was discarded." };
  const slow = { code: "timeout", message: "Gemini timed out. Try again later." };
  const wrote = (narrative, more = {}) => ({ ...local, mode: "gemini", narrative, ...more });
  // Every kind of failure leaves the local explanation as it was and asks for consent again.
  for (const [status, json, text] of [
    [502, { detail: invalid }, "could not be verified"],
    [504, { detail: slow }, "timed out"],
    [200, wrote([]), "in a form we can’t check"],
    [200, wrote([{ topic: "skills", text: "No source.", sources: [] }]), "in a form we can’t check"],
    [200, wrote([], { generation: "old" }), "in a form we can’t check"],
    [0, null, "can’t be reached"],
    [503, { detail: { code: "unavailable" } }, "isn’t switched on here"],
  ]) {
    answer = [status, json];
    await request();
    await detail.locator(".gemini .notice", { hasText: text }).waitFor();
    assert.equal(await claims.count(), count);
    assert.equal(await detail.locator(".narrative").count(), 0);
    assert(await ask.isDisabled());
  }
  assert((await detail.locator(".explanation").innerText()).startsWith(before.slice(0, 400)));

  const skill = local.claims.find((c) => c.section === "skills");
  const open = local.claims.find((c) => c.student === "not yet") ?? local.claims.at(-1);
  const source = (claim, more) => ({
    text: claim.quote,
    note: "",
    student: claim.student ?? "",
    reference: claim.reference,
    url: null,
    ...more,
  });
  const course = "https://learn.saylor.org/course/engl101";
  const narrative = [
    {
      topic: "skills",
      text: `You confirmed ${skill.quote}, which O*NET lists for this career.`,
      sources: [source(skill)],
    },
    {
      topic: "preparation",
      text: `You said not yet to ${open.quote}, so it could be a next step.`,
      sources: [source(open)],
    },
    {
      topic: "resources",
      text: "English Composition I is a reviewed course for Writing.",
      sources: [
        source({ quote: "English Composition I" }, { note: "Reviewed course", url: course, reference: null }),
      ],
    },
  ];
  answer = [200, wrote(narrative, { withheld: "work" })];
  await request();
  const written = detail.locator(".narrative");
  // The button is gone, so the keyboard moves to what replaced it.
  await written.locator("h4:focus", { hasText: "Written by Google Gemini" }).waitFor();
  for (const { text, sources } of narrative) {
    const item = written.locator(".claims > li", { hasText: text });
    assert((await item.locator(".cited").innerText()).includes(sources[0].text));
  }
  assert((await written.innerText()).includes(`${skill.reference.source_file}, row`));
  assert.equal(await written.locator(".cited a").getAttribute("href"), course);
  await written.getByText("“What the work involves” didn’t pass the check").waitFor();
  assert.equal(await detail.locator(".gemini").count(), 0);
  // The local reasons stay below, complete and unchanged.
  assert.equal(await claims.count(), count + narrative.length);
  assert((await detail.locator(".explanation").innerText()).includes(local.claims[1].text));
  assert.doesNotMatch(await written.innerText(), /%|score|rank/i);
  await fits(page, "written explanation");

  assert(asked.length === 8 && asked.every((body) => body.adult_consent === true));
  assert.deepEqual(errors, []);
  console.log("explanation passed");
});
