import type { Preparation } from "../api/matches";

/** O*NET stores "Structured query language SQL". Lead with the short form people say. */
export function shortName(name: string) {
  const found = /^(.*[a-z].*) ([A-Z][A-Z0-9]{1,6})$/.exec(name);
  if (!found) return name;
  const [, phrase, short] = found;
  const words = phrase.toLowerCase();
  if (!words.split(/[\s/-]+/).some((w) => w.startsWith(short[0].toLowerCase())))
    return name;
  let at = -1;
  for (const letter of short.toLowerCase().replace(/\d/g, "")) {
    at = words.indexOf(letter, at + 1);
    if (at < 0) return name;
  }
  return short;
}

/** O*NET importance runs from 1 (not important) to 5 (extremely important). */
export function importanceWord(value: number) {
  if (value >= 4) return "Very important";
  if (value >= 3) return "Important";
  if (value >= 2) return "Somewhat important";
  return "Minor";
}

export const sentence = (text: string) =>
  text ? text[0].toUpperCase() + text.slice(1).toLowerCase() : text;

const plainDegree = (text: string) =>
  text.split(" - ")[0].replace(/ \(such as a GED\)/, "").replace("'", "’");

/** Name an education level only when most US respondents gave it. O*NET withholds some answers,
 *  so a smaller share might not really be the most common one. */
export function preparationLine(preparation: Preparation | null | undefined) {
  if (!preparation) return "Preparation not reported";
  const { education, education_share, label } = preparation;
  if (education && Number(education_share) >= 50)
    return `Usually ${article(plainDegree(education))}`;
  return sentence(label.replace(/ needed$/i, ""));
}

const article = (degree: string) => {
  const text = degree.toLowerCase();
  return /^(some|less|post-doctoral)/.test(text)
    ? text
    : (/^[aeiou]/.test(text) ? "an " : "a ") + text;
};

export const educationName = (text: string) => sentence(plainDegree(text));

export const count = (n: number, one: string, many = one + "s") =>
  `${n.toLocaleString("en-IN")} ${n === 1 ? one : many}`;

export function listNames(names: string[]) {
  if (names.length < 2) return names.join("");
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
}

export function rupees(value: number | null) {
  return value === null
    ? "Cost not published"
    : value === 0
      ? "Free"
      : "₹" + value.toLocaleString("en-IN");
}

/** Compare names the way the server does: Unicode-normalised, single-spaced, case-insensitive. */
export const nameKey = (text: string) =>
  text.normalize("NFKC").trim().replace(/\s+/g, " ").toLowerCase();

export const splitEntries = (text: string) =>
  text
    .split(/[,\n;•]/)
    .map((item) => item.trim())
    .filter(Boolean);

/** "2026-12-23" as "23 December 2026". Anything else is shown as given. */
export function longDate(value: string) {
  const day = value.slice(0, 10);
  return /^\d{4}-\d{2}-\d{2}$/.test(day)
    ? new Date(day + "T00:00:00").toLocaleDateString("en-GB", { dateStyle: "long" })
    : value;
}

/** The opening sentence, for places that only need the gist. */
export const gist = (text: string) => text.split(/(?<=[a-z)]{2}\.)\s+(?=[A-Z])/)[0];
