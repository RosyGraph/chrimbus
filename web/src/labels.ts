import type { Entry } from "./library";

// Give the older filenames readable titles while keeping the original link keys.
const titles: Record<string, string> = {
  rgchase: "RG Chase",
  "v0-rg_chase": "RG Chase (Classic)",
  "v0-magi_searching_for_a_king": "Magi Searching for a King",
  "v0-blue_to_white": "Blue to White",
  "v0-red_to_white": "Red to White",
  rule110: "Rule 110",
  rule30: "Rule 30",
  "v0-nye": "New Year's Eve",
  "v0-dvd_bounce": "DVD Bounce",
  "v0-tree": "Christmas Tree",
};

export function titleFor(entry: Entry) {
  if (entry.source !== "repo") return entry.name;
  return (
    titles[entry.name] ??
    entry.name
      .replace(/^v0-(?:\d+_)?/, "")
      .replace(/[-_]/g, " ")
      .replace(/\b(ca|rg)\b/g, (word) => word.toUpperCase())
      .replace(/\b\w/g, (letter) => letter.toUpperCase())
  );
}

// Each cell in covers.webp is a 20px illustration. New animations get a
// default tile until they match a category, without fetching their frames.
const covers: [RegExp, number, string][] = [
  [/twinkly/, 0, "ice"],
  [/candy/, 1, "rose"],
  [/tree/, 2, "pine"],
  [/gamer/, 11, "violet"],
  [/rainbow/, 3, "violet"],
  [/star/, 4, "gold"],
  [/gentle/, 5, "ice"],
  [/matrix/, 7, "pine"],
  [/magi|white/, 8, "violet"],
  [/nye|random|carnival/, 9, "rose"],
  [/chrimbus/, 10, "pine"],
  [/rule|ca$/, 13, "violet"],
  [/meteor/, 14, "violet"],
  [/circle|dvd|pinwheel|radial/, 15, "violet"],
  [/chase|wave/, 16, "ice"],
  [/brazil|mexico/, 17, "pine"],
  [/snake/, 18, "pine"],
  [/red|strobe/, 19, "rose"],
  [/snow/, 22, "ice"],
  [/gradient/, 23, "rose"],
];

export function coverFor(entry: Entry): [number, string] {
  if (entry.source === "local") return [20, "ice"];
  if (entry.source === "shared") return [21, "pine"];
  const match = covers.find(([pattern]) => pattern.test(entry.name));
  return match ? [match[1], match[2]] : [12, "violet"];
}
