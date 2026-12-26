// Shared steps for the browser suites. Selectors follow what a student sees.
const { chromium } = require("playwright-core");
const assert = require("node:assert/strict");

const origin = process.env.TEST_ORIGIN || "http://127.0.0.1:5173";

/** The interpreter running local.py. It has the packages that build the test documents. */
exports.python = process.env.PYTHON || "python";

/** Run one suite in its own browser and always close it. */
exports.run = (suite) =>
  (async () => {
    const browser = await chromium.launch(
      process.env.CHROME_PATH
        ? { executablePath: process.env.CHROME_PATH }
        : { channel: process.env.BROWSER_CHANNEL || "chrome" },
    );
    try {
      await suite(browser);
    } finally {
      await browser.close();
    }
  })().catch((e) => {
    console.error(e);
    process.exitCode = 1;
  });

exports.url = (hash = "") => origin + "/" + hash;

exports.fits = async (page, view, widths = [1280, 768, 430, 412, 390, 360, 320]) => {
  for (const width of widths) {
    await page.setViewportSize({ width, height: 850 });
    assert(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      view + " overflow " + width,
    );
  }
  await page.setViewportSize({ width: 1280, height: 900 });
};

/** Keep the next matching request waiting until the returned function is called. */
exports.hold = async (page, pattern) => {
  let release;
  const gate = new Promise((done) => (release = done));
  await page.route(
    pattern,
    async (route) => {
      await gate;
      await route.continue();
    },
    { times: 1 },
  );
  return release;
};

exports.skillBox = (page) =>
  page.getByRole("combobox", { name: "Skill or tool" });

/** Only the suggestion list. Native select options share the same role. */
exports.suggestions = (page) => page.locator("[role=listbox] [role=option]");

/** Pick a suggestion by name, then answer the confirmation. */
exports.addSkill = async (page, name, answer = "I have this") => {
  await exports.skillBox(page).fill(name);
  await exports
    .suggestions(page)
    .filter({ has: page.locator("strong", { hasText: new RegExp(`^${name}$`) }) })
    .first()
    .click();
  await page
    .locator(".confirm-skill")
    .getByRole("button", { name: answer, exact: true })
    .click();
};

exports.addContext = async (page, role, text) => {
  await page.locator(".context-entry select").selectOption(role);
  await page.getByRole("combobox", { name: "Subject or activity" }).fill(text);
  await page.locator(".context-entry [role=option]").first().click();
};

/** Open an optional notes section on the profile page. */
exports.openNotes = async (page, title) => {
  const section = page
    .locator(".background details")
    .filter({ has: page.locator("summary", { hasText: title }) });
  if (!(await section.evaluate((el) => el.open)))
    await section.locator("summary").click();
};

exports.findMatches = async (page) => {
  await page.getByRole("button", { name: "See my matches" }).click();
  await page.locator(".match-list > li").first().waitFor();
};
