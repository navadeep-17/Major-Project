// Run against the local build and disposable backend started by local.sh.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const { join } = require("node:path");
const { run, url, fits, addSkill, openNotes } = require("./helpers.cjs");

const root = join(__dirname, "../..");
const docs = JSON.parse(
  execFileSync(
    join(root, ".venv/bin/python"),
    [
      "-c",
      `
import json, base64
from backend.tests.test_resumes import docx, pdf
lines=["Skills: Writing, Active Listenng","Education","Design studies","Projects",
       "Layout exercise","Certifications","Workshop"]
print(json.dumps([base64.b64encode(x).decode() for x in [pdf(lines),docx(lines),pdf(scan=True)]]))
`,
    ],
    { cwd: root },
  ),
);
const input = (i) => ({
  name: i === 1 ? "test.docx" : "test.pdf",
  mimeType:
    i === 1
      ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      : "application/pdf",
  buffer: Buffer.from(docs[i], "base64"),
});

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(20000);
  let uploads = 0,
    external = 0,
    errors = 0,
    saves = 0;
  page.on("pageerror", () => errors++);
  page.on("request", (req) => {
    if (!req.url().startsWith("http://127.0.0.1:")) external++;
    if (req.method() !== "POST") return;
    if (req.url().endsWith("/resumes/review")) uploads++;
    if (req.url().includes("/account/")) saves++;
    if (req.url().endsWith("/recommendations/explain")) external++;
  });
  await page.goto(url("#profile"));
  const panel = page.locator(".resume");
  const button = (name) => panel.getByRole("button", { name, exact: true });
  await openNotes(page, "Interests and goals");
  await page.locator("[name=interests]").fill("illustration");
  await openNotes(page, "Qualifications, projects");
  await addSkill(page, "Writing", "Not yet");
  await page.getByText("Use my résumé", { exact: true }).click();

  // Consent is asked for each file, after the file is chosen.
  const review = async (file) => {
    assert(await panel.getByRole("checkbox").isDisabled());
    await panel.locator("input[type=file]").setInputFiles(file);
    assert(await button("Read my résumé").isDisabled());
    await panel.getByRole("checkbox").check();
    await button("Read my résumé").click();
  };
  await review(input(2));
  await panel.getByText(/Scanned or blank/).waitFor();
  await review({ ...input(0), buffer: Buffer.alloc(2097153) });
  await panel.getByText(/Choose a file up to/).waitFor();
  assert.equal(uploads, 1);

  // Nothing is ticked for the student, and discarding leaves no trace.
  await review(input(0));
  await panel.getByRole("heading", { name: "Check what we found" }).waitFor();
  assert.equal(await panel.locator("input[type=checkbox]:checked").count(), 0);
  assert(await button("Add to my profile").isDisabled());
  await fits(page, "résumé review");
  await button("Discard this résumé").click();
  assert.equal(await page.locator("[name=projects]").inputValue(), "");
  assert.equal(await page.locator("[data-skill]").count(), 1);

  await review(input(1));
  const exact = panel.locator(".review-row[data-match=exact]");
  const fuzzy = panel.locator(".review-row[data-match=candidates]");
  // An earlier "not yet" wins until the student changes it.
  await exact.getByText(/You already said “not yet”/).waitFor();
  assert(await exact.getByRole("checkbox").isDisabled());
  assert(await fuzzy.getByRole("checkbox").isDisabled());

  // A correction to a skill that is already listed can't be added twice.
  await exact.getByRole("button", { name: "Not what you meant?" }).click();
  await exact.locator("select").selectOption({ label: "Active Listening" });
  await exact.getByRole("checkbox").check();
  await fuzzy.locator("select").selectOption({ label: "Active Listening" });
  await fuzzy.getByRole("checkbox").check();
  const project = panel.locator("[data-section=projects] .review-row");
  await project.locator("input:not([type=checkbox])").fill("Revised layout");
  await project.getByRole("checkbox").check();
  await panel
    .locator("[data-section=qualifications] .review-row")
    .getByRole("checkbox")
    .check();
  await button("Add 4 to my profile").click();
  await panel.getByRole("alert").waitFor();
  assert.equal(await page.locator("[name=projects]").inputValue(), "");
  assert.equal(await page.locator("[data-skill]").count(), 1);
  await exact.getByRole("checkbox").uncheck();
  await button("Add 3 to my profile").click();
  assert.equal(
    await page.locator("[name=projects]").inputValue(),
    "Revised layout",
  );
  assert.equal(await page.locator("[name=certifications]").inputValue(), "");
  assert.equal(
    await page.locator("[name=interests]").inputValue(),
    "illustration",
  );
  await page.locator("[data-skill='Active Listening']").getByText("from résumé").waitFor();
  await fits(page, "profile after résumé");

  const post = (path) => (r) =>
    r.url().endsWith(path) && r.request().method() === "POST";
  const validated = page.waitForResponse(post("/profiles/validate"));
  const ranked = page.waitForResponse(post("/recommendations/skills"));
  await page.getByRole("button", { name: "See my matches" }).click();
  const { profile } = await (await validated).json();
  assert.equal(profile.skills[0].possession, "does_not_have_skill");
  assert.equal(profile.skills[1].source, "resume_self_reported");
  assert.equal(profile.skills[1].name, "Active Listening");
  assert.equal(profile.skills[1].proficiency, "unknown");
  assert.deepEqual(profile.qualifications, ["Design studies"]);
  // Notes stay on the profile. They are never sent for ranking.
  const sent = (await ranked).request().postDataJSON();
  assert.deepEqual(sent.projects, []);
  assert.deepEqual(sent.qualifications, []);
  assert.deepEqual(sent.skills, profile.skills);

  await page.locator(".match-list > li").first().waitFor();
  await page.getByRole("link", { name: "Compare my skills" }).click();
  await page.getByText("You confirmed this from your résumé.").waitFor();
  await page.getByRole("link", { name: "Learning plan" }).last().click();
  await page.getByText("Practise something you already have").click();
  const present = page
    .locator(".goals label")
    .filter({ hasText: "Active Listening" });
  assert.equal(await present.getAttribute("data-status"), "has_skill");
  assert(!(await present.getByRole("checkbox").isChecked()));
  // Only the reported "not yet" starts ticked, and only when it matters here.
  for (const goal of await page.locator(".goals input:checked").all())
    assert.equal(
      await goal.locator("..").getAttribute("data-status"),
      "does_not_have_skill",
    );
  await present.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create my roadmap" }).click();
  await page.locator(".plan-output h2:focus").waitFor();
  assert.equal(uploads, 3);
  assert.equal(external + saves + errors, 0);
  console.log(
    "PDF, DOCX, scan, size, consent, discard, correction, conflicts, validation, matches, comparison, plan and responsive checks passed.",
  );
});
