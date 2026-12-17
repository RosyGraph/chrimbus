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
