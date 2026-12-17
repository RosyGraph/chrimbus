import { type Entry, galleryURL, submission } from "./library";

const key = "chrimbus.favorites";
const saved = new Set<string>();
// Local files only exist in this tab. Never store their names or contents.
const local = new Set<Entry>();

try {
  const ids: unknown = JSON.parse(localStorage.getItem(key) ?? "[]");
  if (Array.isArray(ids)) {
    for (const id of ids) if (typeof id === "string") saved.add(id);
  }
} catch {
  // Storage can be blocked by the browser. Keep favorites in memory.
}

function idFor(entry: Entry) {
  return entry.source === "shared"
    ? "submission:" + entry.id
    : "repo:" + entry.name;
}

export function isFavorite(entry: Entry) {
  return entry.source === "local" ? local.has(entry) : saved.has(idFor(entry));
}

export function toggleFavorite(entry: Entry) {
  if (entry.source === "local") {
    if (local.has(entry)) local.delete(entry);
    else local.add(entry);
    return;
  }
  const id = idFor(entry);
  if (saved.has(id)) saved.delete(id);
  else saved.add(id);
  try {
    localStorage.setItem(key, JSON.stringify([...saved]));
  } catch {
    // The in-memory set still works for this tab.
  }
}

export function favorites(repo: Entry[], shared: Entry[]) {
  const entries = repo.filter(isFavorite);
  if (galleryURL) {
    // A saved submission may be older than the pages already loaded.
    for (const id of saved) {
      const match = /^submission:([1-9]\d*)$/.exec(id);
      if (!match || !Number.isSafeInteger(Number(match[1]))) continue;
      entries.push(
        shared.find((entry) => idFor(entry) === id) ??
          submission(Number(match[1])),
      );
    }
  }
  return [...entries, ...local];
}
