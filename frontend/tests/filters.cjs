// The open career always belongs to the filtered list, at every width and through history.
const assert = require("node:assert/strict");
const { run, url, addSkill, findMatches } = require("./helpers.cjs");

run(async (browser) => {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  page.setDefaultTimeout(30000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));

  const items = page.locator(".match-list > li");
  const opened = page.locator("#match-title");
  const family = page.getByLabel("Career family");
  const zone = page.getByLabel("Preparation");
  const codes = () => items.evaluateAll((all) => all.map((el) => el.dataset.code));
  const current = () => page.locator(".match-list [aria-current]");
  const code = (el) => el.evaluate((node) => node.closest("[data-code]").dataset.code);
  const title = (id) => page.locator(`[data-code="${id}"] h3`).innerText();
  const settled = () =>
    page.evaluate(() => new Promise((done) => requestAnimationFrame(() => setTimeout(done, 50))));
  /** Follow a link inside the page. Loading the same address again would clear the matches. */
  const visit = async (hash) => {
    await page.evaluate((to) => (window.location.hash = to), hash);
    await settled();
  };
  /** List, highlight, open career and address must all name the same match. */
  const agree = async (note) => {
    await settled();
    const listed = await codes();
    assert(listed.length, note);
    assert.equal(await current().count(), 1, note);
    const id = await code(current());
    assert.equal((await opened.innerText()).trim(), (await title(id)).trim(), note);
    const linked = decodeURIComponent(new URL(page.url()).hash).split("/")[1];
    if (linked) assert.equal(linked, id, note + ": the address names another career");
    return id;
  };

  await page.goto(url("#profile"));
  for (const skill of ["Programming", "Writing", "Mathematics"]) await addSkill(page, skill);
  await findMatches(page);
  const all = await codes();
  assert.equal(all.length, 8);
  await agree("unfiltered");

  // Try every value of both filters with every match open.
  for (const filter of [family, zone]) {
    const values = await filter.locator("option").evaluateAll((o) => o.map((x) => x.value));
    assert(values.length > 2, "this profile must give a filter something to do");
    for (const value of values.filter(Boolean)) {
      for (const id of [all[0], all[7]]) {
        await visit("#results/" + id);
        await filter.selectOption(value);
        const open = await agree(`${value} with ${id} open`);
        const listed = await codes();
        assert.equal(open, listed.includes(id) ? id : listed[0]);
        await filter.selectOption("");
      }
    }
  }

  // Two filters with nothing in common show no career at all, and clearing brings one back.
  const pairs = [];
  for (const f of await family.locator("option").evaluateAll((o) => o.map((x) => x.value)))
    for (const z of await zone.locator("option").evaluateAll((o) => o.map((x) => x.value)))
      if (f && z) pairs.push([f, z]);
  let empty = false;
  await visit("#results/" + all[0]);
  const checks = page.locator(".compare-check input");
  await checks.nth(0).check();
  await checks.nth(1).check();
  for (const [f, z] of pairs) {
    await family.selectOption(f);
    await zone.selectOption(z);
    await settled();
    if (await items.count()) continue;
    empty = true;
    await page.getByText("None of your matches fit both filters").waitFor();
    assert.equal(await opened.count(), 0, "an empty list still shows a career");
    // Careers picked for comparison stay picked.
    await page.getByText("2 careers picked").waitFor();
    await page.getByRole("button", { name: "Clear filters" }).press("Enter");
    await page.locator(".filters select:focus").waitFor();
    break;
  }
  assert(empty, "no empty combination was tried");
  assert.deepEqual(await codes(), all);
  assert.equal(await page.locator(".compare-check input:checked").count(), 2);
  await agree("cleared");

  // Going back to a match that a filter now hides brings the match back, not another one.
  await visit("#results/" + all[0]);
  const other = await family.locator("option").evaluateAll((o) => o.map((x) => x.value));
  await visit("#results/" + all[7]);
  for (const value of other.filter(Boolean)) {
    await family.selectOption(value);
    await settled();
    if (!(await codes()).includes(all[0])) break;
  }
  assert(!(await codes()).includes(all[0]), "one family must hide the first match");
  await page.goBack();
  assert.equal(await agree("after Back"), all[0]);

  // On a phone the list and the career are separate views.
  await page.setViewportSize({ width: 390, height: 844 });
  await visit("#results");
  const last = other.filter(Boolean).at(-1);
  await family.selectOption(last);
  const [wanted] = await codes();
  await page.locator(`[data-code="${wanted}"] a`).first().click();
  await opened.waitFor();
  assert.equal((await page.locator(".matches-list").isVisible()), false);
  await page.locator(".match-detail .back").click();
  await items.first().waitFor();
  assert.equal(await family.inputValue(), last, "Back to the list keeps the filter");
  assert.equal(await page.locator(".match-detail").isVisible(), false);
  assert.deepEqual(errors, []);
  console.log("filters, selection, comparison picks and history passed");
});
