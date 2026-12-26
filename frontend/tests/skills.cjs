// Prepared machine only. Synthetic document, default workflow, real API.
const { execFileSync } = require("node:child_process");
const assert = require("node:assert/strict");
const { join } = require("node:path");
const {
  python,
  run,
  url,
  fits,
  skillBox,
  suggestions,
  addSkill,
  addContext,
} = require("./helpers.cjs");

const root = join(__dirname, "../..");
const lines = [
  "B.Tech Computer Science",
  "Skills: Programming",
  "Projects",
  "Built a library API with Python, Django and PostgreSQL.",
  "Experience",
  "Packaged the library with Docker.",
  "No experience with Excel.",
  "Certifications",
  "Git fundamentals workshop",
];

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const ranked = () =>
    page.waitForResponse(
      (r) =>
        r.request().method() === "POST" &&
        r.url().endsWith("/recommendations/skills"),
    );

  // Words that aren't an exact name still lead to the listed tool, unconfirmed.
  await page.goto(url("#profile"));
  await skillBox(page).fill("Python programming language");
  await suggestions(page)
    .filter({ has: page.locator("strong", { hasText: /^Python$/ }) })
    .click({ timeout: 120000 });
  await page.locator(".confirm-skill").getByRole("heading", { name: "Python" }).waitFor();
  assert.equal(await page.locator("[data-skill]").count(), 0);
  await page.locator(".confirm-skill").getByRole("button", { name: "Cancel" }).click();
  await skillBox(page).fill("");

  // Part of a name is enough.
  await skillBox(page).fill("Pyth");
  await suggestions(page)
    .filter({ has: page.locator("strong", { hasText: /^Python$/ }) })
    .waitFor();
  await skillBox(page).fill("");

  // A pasted list is matched, then confirmed one by one.
  await page.getByText("Paste a list", { exact: true }).click();
  await page.locator("[name=bulk]").fill("Writing, Excel; public speaking; zzqx nonsense");
  await page.getByRole("button", { name: "Find these skills" }).click();
  await page.locator(".bulk .review-row").first().waitFor();
  assert.equal(await page.locator(".bulk input:checked").count(), 0);
  // A paraphrase is flagged and never assumed. Nonsense gets no suggestion at all.
  const guess = page.locator(".bulk .review-row").filter({ hasText: "public speaking" });
  await guess.getByText("Close match, please check").waitFor();
  assert.equal(await guess.locator("select").inputValue(), "");
  assert(await guess.getByRole("checkbox").isDisabled());
  const nonsense = page.locator(".bulk .review-row").filter({ hasText: "zzqx" });
  assert.equal(await nonsense.locator("select").count(), 0);
  assert.equal(await page.locator("[data-skill]").count(), 0);

  await page.getByText("Use my résumé", { exact: true }).click();
  const panel = page.locator(".resume");
  await panel.locator("input[type=file]").setInputFiles({
    name: "fiction.docx",
    mimeType:
      "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    buffer: execFileSync(
      python,
      [
        "-c",
        "import json,sys;from backend.tests.test_resumes import docx;sys.stdout.buffer.write(docx(json.loads(sys.argv[1])))",
        JSON.stringify(lines),
      ],
      { cwd: root },
    ),
  });
  await panel.getByRole("checkbox").check();
  await panel.getByRole("button", { name: "Read my résumé" }).click();
  const boxes = panel.locator(".review-row[data-match] input[type=checkbox]");
  await boxes.first().waitFor();
  assert.equal(await boxes.count(), 6);
  for (const box of await boxes.all()) await box.check();
  await panel.getByRole("button", { name: "Add 6 to my profile" }).click();
  const pending = ranked();
  await page.getByRole("button", { name: "See my matches" }).click();
  const response = await pending;
  assert.equal(response.status(), 200);
  assert(!("answers" in response.request().postDataJSON()));
  const data = await response.json();
  assert.equal(data.encoded.length, 6);
  assert.equal(data.suggestions.length, 8);

  // The screen keeps the server's order and exact values, without printing a score.
  const cards = page.locator(".match-list > li");
  await cards.first().waitFor();
  assert.deepEqual(
    await cards.evaluateAll((nodes) =>
      nodes.map((n) => [n.dataset.code, Number(n.dataset.score)]),
    ),
    data.suggestions.map((r) => [r.occupation.occupation_id, r.score]),
  );
  await fits(page, "matches");

  // The examiner's view recalculates the score from whatever fields the ranker reports.
  await page.getByRole("link", { name: "See the calculation behind this match" }).click();
  await page.getByText(/The recalculated score agrees/).waitFor();
  assert((await page.locator(".inspect").innerText()).includes(data.method));
  await page.locator(".trace").getByText("Raw response").click();
  const trace = JSON.parse(await page.locator(".trace pre").innerText());
  assert.equal(trace.occupation_id, data.suggestions[0].occupation.occupation_id);
  assert.equal(trace.score, data.suggestions[0].score);
  assert(Math.abs(trace.reconstructed - trace.score) < 1e-4);
  assert.equal(trace.student.length, 32);
  const terms = await page
    .locator(".trace details[open] .numbers")
    .first()
    .locator("tfoot td")
    .innerText();
  assert(Math.abs(Number(terms) - trace.score) < 1e-3);
  // The links shown must account for all of the attention.
  await page.getByText("O*NET links the graph network read").click();
  const kinds = page.getByRole("region", { name: "O*NET links" }).locator("tbody tr");
  await kinds.first().waitFor();
  assert.equal(await kinds.count(), trace.links.length);
  assert(Math.abs(trace.links.reduce((all, g) => all + g.attention, 0) - 1) < 1e-4);
  await fits(page, "links");
  await page.getByText("Attention on each of your skills").click();
  await page.locator(".trace .bars li").nth(5).waitFor();
  assert.equal(await page.locator(".trace .bars li").count(), 6);
  await fits(page, "calculation");
  await page.locator(".back").click();

  await page.getByRole("link", { name: "Compare my skills" }).click();
  await page.locator(".tally").waitFor();
  await page.getByText("Tools people use in this work").click();
  await page
    .locator(".tools li[data-status=has_skill]")
    .filter({ hasText: "Python" })
    .waitFor();
  await page.getByText("Where these ratings come from").click();
  await page.getByText(/Skills\.txt, row/).first().waitFor();
  await page.getByRole("link", { name: "Learning plan" }).last().click();

  // A tool the student has is offered, never assumed.
  await page.locator(".tool-goals summary").click();
  await page.getByLabel("Find a tool").fill("Python");
  const goal = page
    .locator(".tool-goals li:visible label")
    .filter({ has: page.locator("strong", { hasText: /^Python$/ }) });
  assert.equal(await goal.getAttribute("data-status"), "has_skill");
  assert(!(await goal.getByRole("checkbox").isChecked()));
  await goal.getByRole("checkbox").check();
  await page
    .locator(".goals label")
    .filter({ hasText: "Complex Problem Solving" })
    .first()
    .getByRole("checkbox")
    .check();
  await page.getByLabel("Hours a week").fill("5");
  await page.getByRole("button", { name: "Create my roadmap" }).click();
  const steps = page.locator(".route-stop");
  await steps.first().waitFor();
  assert((await steps.count()) >= 2);
  for (const step of await steps.all()) {
    assert.match(await step.locator("h3 a").getAttribute("href"), /^https:/);
    await step.getByText("You’re done when").waitFor();
  }
  await page
    .locator(".route-steps dd")
    .filter({ hasText: /^Python/ })
    .first()
    .waitFor();
  await fits(page, "roadmap");
  // Changing the plan brings the answers back and drops the old route.
  await page.getByRole("button", { name: "Change this plan" }).click();
  assert.equal(await page.locator(".route").count(), 0);
  assert.equal(await page.getByLabel("Hours a week").inputValue(), "5");

  await page.goto(url("#profile"));
  await addContext(page, "activity", "Design software applications.");
  await page
    .locator(".context-list")
    .getByText("Design software applications")
    .waitFor();
  const again = ranked();
  await page.getByRole("button", { name: "See my matches" }).click();
  const rerank = await again;
  const [chosen] = rerank.request().postDataJSON().contexts;
  assert.equal(chosen.role, "activity");
  assert.equal(chosen.confirmed, true);
  assert(chosen.key);
  const updated = await rerank.json();
  assert.equal(updated.context_used.length, 1);
  assert(updated.suggestions.some((s) => s.basis.context > 0));
  const at = updated.suggestions.findIndex((s) =>
    s.reasons.some((r) => r.input_field === "activity"),
  );
  await cards.nth(at).getByRole("link").click();
  await page
    .locator(".context-links")
    .getByText("Design software applications")
    .waitFor();
  await page.getByRole("link", { name: "View career" }).click();
  await page.getByRole("heading", { name: "Typical preparation" }).waitFor();
  await page.getByRole("heading", { name: "What you’d need to know about" }).waitFor();
  await page.getByRole("heading", { name: "Similar careers" }).waitFor();
  await page.getByText(/This describes groups of US jobs/).waitFor();
  await fits(page, "career");

  // A tool the ranking doesn't have can still be added, and the page says what it does.
  await page.goto(url("#profile"));
  await page.reload();
  const note = "doesn’t change your matches yet";
  await skillBox(page).fill("MySQL");
  await suggestions(page).filter({ hasText: note }).first().click();
  await page.locator(".confirm-skill").getByText(note).waitFor();
  await page.locator(".confirm-skill").getByRole("button", { name: "I have this" }).click();
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.getByRole("heading", { name: "Add another skill to get matches" }).waitFor();
  await page.goto(url("#career/15-1242.00/skills"));
  await page.getByText("Tools people use in this work").click();
  await page.locator(".tools li[data-status=has_skill]").filter({ hasText: "MySQL" }).waitFor();

  // A subject that added nothing to a match isn't given as a reason for it.
  await page.goto(url("#profile"));
  await addSkill(page, "Programming");
  await addContext(page, "field", "Biology");
  const last = ranked();
  await page.getByRole("button", { name: "See my matches" }).click();
  const unused = (await (await last).json()).suggestions.filter(
    (s) => !s.basis.context && s.reasons.some((r) => r.input_field === "field"),
  );
  assert(unused.length);
  await page.locator(".left-out").getByText("MySQL counts when you compare careers").waitFor();
  for (const { occupation } of unused) {
    await page.goto(url("#results/" + occupation.occupation_id));
    await page.locator(".match-detail").getByRole("heading", { name: occupation.title }).waitFor();
    assert.equal(await page.locator(".context-links").count(), 0);
  }
  assert.deepEqual(errors, []);
  console.log(
    "confirmed software, eight exact scores, calculation, comparison, roadmap and context passed",
  );
});
