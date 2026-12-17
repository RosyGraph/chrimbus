import { drawFrame, parseGeometry } from "./renderer";
import { validateAnimation } from "./animation";
import { play } from "./player";
import {
  examples,
  galleryURL,
  initialEntry,
  submissions,
  type Entry,
} from "./library";
import { updateShare } from "./share";
import { coverFor, titleFor } from "./labels";
import { favorites, isFavorite, toggleFavorite } from "./favorites";

const button = (id: string) =>
  document.querySelector<HTMLButtonElement>("#" + id)!;
const canvas = document.querySelector<HTMLCanvasElement>("#display")!;
const ctx = canvas.getContext("2d")!;
const title = document.querySelector<HTMLElement>("#playing")!;
const error = document.querySelector<HTMLElement>("#error")!;
const stats = document.querySelector<HTMLElement>("#stats")!;
const status = document.querySelector<HTMLElement>("#status")!;
const toggle = button("toggle");
const previous = button("previous");
const next = button("next");
const shuffle = button("shuffle");
const repeat = button("repeat");
const expand = button("expand");
const glow = button("glow");
const frame = document.querySelector<HTMLInputElement>("#frame")!;
const clock = document.querySelector<HTMLElement>("#clock")!;
const duration = document.querySelector<HTMLElement>("#duration")!;
const search = document.querySelector<HTMLInputElement>("#search")!;
const list = document.querySelector<HTMLElement>("#examples")!;
const notice = document.querySelector<HTMLElement>("#notice")!;
const count = document.querySelector<HTMLElement>("#count")!;
const row = document.querySelector<HTMLTemplateElement>("#row")!;
const more = button("more");
const upload = document.querySelector<HTMLInputElement>("#animation-upload")!;
const sources = {
  repo: button("repo"),
  local: button("local"),
  shared: button("shared"),
  favorites: button("favorites"),
};
type Source = keyof typeof sources;
// Put the seasonal shows first, then the rest of the collection by title.
const featured = [
  "v0-twinkly_snow",
  "v0-candy_cane",
  "v0-tree",
  "v0-rainbow_wave",
  "gentle-snowfall",
  "v0-04_star",
  "v0-matrix_rain",
  "gamer-rainbow",
];
const rank = (entry: Entry) => {
  const i = featured.indexOf(entry.name);
  return i < 0 ? featured.length : i;
};
const repo = [...examples].sort(
  (a, b) =>
    rank(a) - rank(b) ||
    titleFor(a).localeCompare(titleFor(b), "en", { numeric: true }),
);
const library: Record<Entry["source"], Entry[]> = {
  repo,
  local: [],
  shared: [],
};
let source: Source = "repo";
let current: Entry | undefined;
let pending: Entry | undefined;
const buttons = new Map<Entry, HTMLButtonElement>();
let selection: AbortController | undefined;
let pageRequest: AbortController | undefined;
let before: number | undefined;
let pageError = "";
let stop = () => {};
let redraw = () => {};

function time(seconds: number) {
  return (
    Math.floor(seconds / 60) +
    ":" +
    String(Math.floor(seconds % 60)).padStart(2, "0")
  );
}

async function geometryForDisplay() {
  const response = await fetch(`${import.meta.env.BASE_URL}geometry.json`);
  if (!response.ok) throw new Error("Could not load display geometry");
  return parseGeometry(await response.json());
}
let geometry: ReturnType<typeof geometryForDisplay> | undefined;

function loadGeometry() {
  geometry ??= geometryForDisplay().catch((err) => {
    geometry = undefined;
    throw err;
  });
  return geometry;
}

function icon(
  control: HTMLButtonElement,
  name: string,
  label: string,
  key: string,
) {
  control.querySelector("use")!.setAttribute("href", `#icon-${name}`);
  control.setAttribute("aria-label", label);
  control.title = `${label} (${key})`;
}

function setPlaying(playing: boolean) {
  icon(toggle, playing ? "pause" : "play", playing ? "Pause" : "Play", "Space");
  document.body.classList.toggle("playing", playing);
  status.textContent = playing ? "Preview" : "Paused";
}

async function select(entry: Entry) {
  selection?.abort();
  const request = new AbortController();
  selection = request;
  error.textContent = "";
  pending = entry;
  updateSelection();
  try {
    const [map, data] = await Promise.all([
      loadGeometry(),
      entry.load(request.signal),
    ]);
    if (request.signal.aborted) return;
    const { frames, fps } = validateAnimation(data);
    // Keep the current show running until its replacement validates.
    stop();
    current = entry;
    title.textContent = titleFor(entry);
    title.title = entry.name;
    stats.textContent = `${frames[0].length} LEDs  ·  ${fps} fps  ·  ${frames.length.toLocaleString()} ${frames.length === 1 ? "frame" : "frames"}`;
    duration.textContent = time(frames.length / fps);
    frame.max = String(frames.length - 1);
    frame.disabled = toggle.disabled = false;
    let index = 0;
    redraw = () => {
      drawFrame(ctx, frames[index], map, glow.ariaPressed === "true");
      frame.value = String(index);
      frame.style.setProperty(
        "--progress",
        `${(100 * index) / Math.max(frames.length - 1, 1)}%`,
      );
      clock.textContent = time(index / fps);
      frame.setAttribute(
        "aria-valuetext",
        `${clock.textContent} of ${duration.textContent}`,
      );
    };
    let paused = false;
    function resume() {
      paused = false;
      setPlaying(true);
      stop = play(fps, () => {
        if (index === frames.length - 1 && repeat.ariaPressed !== "true") {
          pause();
          return;
        }
        index = (index + 1) % frames.length;
        redraw();
      });
    }
    function pause() {
      paused = true;
      stop();
      setPlaying(false);
    }
    toggle.onclick = () => {
      if (!paused) return pause();
      if (index === frames.length - 1) {
        index = 0;
        redraw();
      }
      resume();
    };
    frame.oninput = () => {
      index = frame.valueAsNumber;
      redraw();
    };
    redraw();
    resume();
    updateShare(entry);
  } catch (err) {
    if (request.signal.aborted) return;
    if (!current) title.textContent = "Select an animation";
    error.textContent = `${entry.name} — ${err instanceof Error ? err.message : "Could not load animation"}`;
  } finally {
    if (!request.signal.aborted) {
      pending = undefined;
      updateSelection();
    }
  }
}

function sameEntry(entry: Entry, other?: Entry) {
  return (
    entry === other ||
    (entry.source === "shared" &&
      other?.source === "shared" &&
      entry.id === other.id)
  );
}

function matchesQuery(entry: Entry, query: string) {
  const normalize = (s: string) => s.toLowerCase().replace(/[-_ ]+/g, " ");
  return (
    normalize(entry.name).includes(normalize(query)) ||
    normalize(titleFor(entry)).includes(normalize(query))
  );
}

function renderList() {
  const entries =
    source === "favorites"
      ? favorites(library.repo, library.shared)
      : library[source];
  const query = search.value.trim();
  const matches = entries.filter((entry) => matchesQuery(entry, query));
  count.textContent = String(matches.length);
  const shared = source === "shared";
  more.hidden = !shared || !before;
  more.disabled = !!pageRequest;
  if (shared && pageRequest) notice.textContent = "Loading submissions…";
  else if (shared && pageError) notice.textContent = pageError;
  else if (shared && !entries.length)
    notice.textContent = "No submissions yet.";
  else if (source === "favorites" && !entries.length)
    notice.textContent = "Tap the heart next to an animation to save it here.";
  else if (source === "local" && !entries.length)
    notice.textContent =
      "Open a JSON file to preview it here. Files stay in this tab.";
  else if (!matches.length)
    notice.textContent = "No matches. Try another search.";
  else notice.textContent = "";
  buttons.clear();
  const fragment = document.createDocumentFragment();
  matches.forEach((entry, index) => {
    const item = row.content.firstElementChild!.cloneNode(true) as HTMLElement;
    const selectButton = item.querySelector<HTMLButtonElement>(".file-button")!;
    const name = titleFor(entry);
    selectButton.querySelector(".name")!.textContent = name;
    selectButton.title = entry.name;
    selectButton.onclick = () => {
      select(entry);
      if (canvas.getBoundingClientRect().top < 0) {
        document.querySelector("#player")!.scrollIntoView({ block: "start" });
      }
    };
    const cover = selectButton.querySelector<HTMLElement>(".cover")!;
    const [tile, tint] = coverFor(entry);
    cover.style.setProperty("--tile", String(tile));
    cover.classList.add(tint);
    const heart = item.querySelector<HTMLButtonElement>(".heart")!;
    heart.setAttribute("aria-label", `Favorite ${name}`);
    function syncHeart() {
      heart.ariaPressed = String(isFavorite(entry));
      heart.title =
        heart.ariaPressed === "true"
          ? "Remove from favorites"
          : "Add to favorites";
    }
    syncHeart();
    heart.onclick = () => {
      toggleFavorite(entry);
      if (source === "favorites") {
        renderList();
        const remaining = list.querySelectorAll<HTMLButtonElement>(".heart");
        (remaining[index] ?? remaining[index - 1] ?? sources.favorites).focus();
      } else syncHeart();
    };
    buttons.set(entry, selectButton);
    fragment.append(item);
  });
  list.replaceChildren(fragment);
  updateSelection();
}

// Keep the focused button in place when a download finishes.
function updateSelection() {
  for (const [entry, control] of buttons) {
    control.ariaPressed = String(sameEntry(entry, current));
    control.querySelector("small")!.textContent = sameEntry(entry, pending)
      ? "Loading…"
      : (entry.status ?? "");
  }
  const canSkip = [...buttons.keys()].some(
    (entry) => !sameEntry(entry, current),
  );
  previous.disabled = next.disabled = shuffle.disabled = !canSkip;
}

function skip(direction: -1 | 0 | 1) {
  const choices = [...buttons.keys()];
  if (!choices.length) return;
  const index = choices.findIndex((entry) =>
    sameEntry(entry, pending ?? current),
  );
  let target: Entry;
  if (direction === 0) {
    if (index >= 0 && choices.length > 1) choices.splice(index, 1);
    target = choices[Math.floor(Math.random() * choices.length)];
  } else {
    const start = index < 0 && direction < 0 ? 0 : index;
    target = choices[(start + direction + choices.length) % choices.length];
  }
  reveal(target);
  select(target);
}

// Only scroll the library. Keep the preview in view on narrow screens.
function reveal(target: Entry) {
  const item = buttons.get(target);
  if (!item) return;
  const rowBounds = item.getBoundingClientRect(),
    viewport = list.getBoundingClientRect();
  if (rowBounds.top < viewport.top)
    list.scrollTop += rowBounds.top - viewport.top;
  if (rowBounds.bottom > viewport.bottom)
    list.scrollTop += rowBounds.bottom - viewport.bottom;
}

async function loadPage(cursor?: number) {
  pageRequest?.abort();
  const request = new AbortController();
  pageRequest = request;
  pageError = "";
  renderList();
  try {
    const page = await submissions(request.signal, cursor);
    if (request.signal.aborted) return;
    library.shared = cursor
      ? library.shared.concat(page.entries)
      : page.entries;
    before = page.next;
  } catch {
    if (request.signal.aborted) return;
    pageError = "Could not load submissions. Select Submissions to retry.";
  } finally {
    if (!request.signal.aborted) {
      pageRequest = undefined;
      if (source === "shared") renderList();
    }
  }
}

function browse(next: Source) {
  source = next;
  for (const control of Object.values(sources)) {
    control.ariaPressed = String(control === sources[next]);
  }
  search.value = "";
  list.scrollTop = 0;
  if (next === "shared") loadPage();
  else renderList();
}

sources.shared.hidden = !galleryURL;
for (const key of Object.keys(sources) as Source[])
  sources[key].onclick = () => browse(key);
more.onclick = () => loadPage(before);
search.oninput = () => {
  list.scrollTop = 0;
  renderList();
};
button("open").onclick = () => upload.click();
upload.onchange = () => {
  const entries = Array.from(upload.files ?? [], (file): Entry => ({
    source: "local",
    name: file.name,
    load: async () => JSON.parse(await file.text()),
  }));
  if (!entries.length) return;
  upload.value = "";
  library.local.unshift(...entries);
  browse("local");
  select(entries[0]);
};
next.onclick = () => skip(1);
previous.onclick = () => skip(-1);
shuffle.onclick = () => skip(0);
repeat.onclick = () => {
  repeat.ariaPressed = String(repeat.ariaPressed !== "true");
};
glow.onclick = () => {
  glow.ariaPressed = String(glow.ariaPressed !== "true");
  redraw();
};
expand.onclick = () => {
  const expanded = document.body.classList.toggle("expanded");
  icon(
    expand,
    expanded ? "collapse" : "expand",
    expanded ? "Exit expanded view" : "Expand player",
    "F",
  );
  for (const el of document.querySelectorAll<HTMLElement>(
    "header,footer,#library",
  ))
    el.inert = expanded;
  if (expanded) expand.focus();
};

document.addEventListener("keydown", (event) => {
  if (
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    (event.target instanceof HTMLInputElement && event.target !== frame)
  )
    return;
  if (event.key === "Escape" && document.body.classList.contains("expanded"))
    expand.click();
  if (event.key === "f" && !event.repeat) expand.click();
  if (event.key === "/" && !document.body.classList.contains("expanded")) {
    event.preventDefault();
    search.focus();
  }
  if (event.code === "Space" && !(event.target instanceof HTMLButtonElement)) {
    event.preventDefault();
    if (!event.repeat) toggle.click();
  }
});

const params = new URLSearchParams(location.search);
const initial = initialEntry(params);
if (initial) {
  browse(initial.source);
  reveal(initial);
  select(initial);
} else if (params.has("animation") || params.has("submission")) {
  browse("repo");
  title.textContent = "Select an animation";
  error.textContent =
    "This animation link is unavailable. Choose another animation from the library.";
} else browse("local");
