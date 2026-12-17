import { drawFrame, parseGeometry } from "./renderer";
import { validateAnimation } from "./animation";
import { play } from "./player";
import { anchorMenu, setupSpeed } from "./menus";
import {
  examples,
  galleryURL,
  initialEntry,
  submissions,
  type Entry,
} from "./library";
import { updateShare } from "./share";
import { titleFor } from "./labels";
import { bindCover } from "./covers";
import { favorites, isFavorite, toggleFavorite } from "./favorites";

const button = (id: string) =>
  document.querySelector<HTMLButtonElement>("#" + id)!;
const canvas = document.querySelector<HTMLCanvasElement>("#display")!;
const ctx = canvas.getContext("2d")!;
const title = document.querySelector<HTMLElement>("#playing")!;
const error = document.querySelector<HTMLElement>("#error")!;
const stats = document.querySelector<HTMLElement>("#stats")!;
const status = document.querySelector<HTMLElement>("#status")!;
const speed = button("speed");
const panel = document.querySelector<HTMLElement>("#library")!;
const jump = button("jump");
const activeIcon = button("active-icon");
const expand = button("expand");
const glow = button("glow");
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
  "v0-snow_accumulate",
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
let rate = 1;
let applySpeed = () => {};
setupSpeed(speed, (value) => {
  rate = value;
  stop();
  applySpeed();
});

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
  document.body.classList.toggle("playing", playing);
  status.textContent = playing ? "Looping" : "Paused";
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
    stats.textContent = `${frames[0].length} LEDs · ${fps} fps`;
    activeIcon.hidden = false;
    bindCover(activeIcon, entry, refreshIcons);
    jump.disabled = speed.disabled = false;
    let index = 0;
    redraw = () =>
      drawFrame(ctx, frames[index], map, glow.ariaPressed === "true");
    function advance(steps: number) {
      index = (index + steps) % frames.length;
      redraw();
    }
    applySpeed = () => {
      setPlaying(rate > 0);
      if (rate > 0) stop = play(fps * rate, advance);
    };
    jump.onclick = () => advance(10 * fps);
    redraw();
    applySpeed();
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

// Keep the library and the larger icon in sync without reloading the show.
function refreshIcons() {
  if (current) bindCover(activeIcon, current, refreshIcons);
  for (const [entry, control] of buttons) {
    bindCover(
      control.parentElement!.querySelector<HTMLButtonElement>(".cover")!,
      entry,
      refreshIcons,
    );
  }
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
      panel.hidePopover();
      select(entry);
      if (canvas.getBoundingClientRect().top < 0) {
        document.querySelector("#player")!.scrollIntoView({ block: "start" });
      }
    };
    bindCover(
      item.querySelector<HTMLButtonElement>(".cover")!,
      entry,
      refreshIcons,
    );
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
}

// Only scroll the library. Keep the preview in view on narrow screens.
function reveal(target: Entry) {
  const item =
    buttons.get(target) ??
    list.querySelector<HTMLButtonElement>('.file-button[aria-pressed="true"]');
  if (!item) return;
  const viewport = list.getBoundingClientRect();
  const bounds = item.getBoundingClientRect();
  if (bounds.top >= viewport.top && bounds.bottom <= viewport.bottom) return;
  // Start on a whole row and keep the selected animation visible.
  let first = item.parentElement!;
  while (
    first.previousElementSibling &&
    bounds.bottom - first.previousElementSibling.getBoundingClientRect().top <=
      viewport.height
  ) {
    first = first.previousElementSibling as HTMLElement;
  }
  list.scrollTop += first.getBoundingClientRect().top - viewport.top;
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

anchorMenu(panel, document.querySelector<HTMLElement>("#selector")!, 420);
panel.addEventListener("toggle", () => {
  if (panel.matches(":popover-open") && current) reveal(current);
});
button("browse").onkeydown = (event) => {
  if (event.key === "ArrowDown") {
    event.preventDefault();
    panel.showPopover();
    search.focus();
  }
};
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
glow.onclick = () => {
  glow.ariaPressed = String(glow.ariaPressed !== "true");
  redraw();
};
let timer: number;
function revealTools() {
  document.body.classList.remove("idle");
  clearTimeout(timer);
  if (document.body.classList.contains("expanded")) {
    timer = window.setTimeout(() => {
      if (!document.querySelector(":popover-open"))
        document.body.classList.add("idle");
    }, 1800);
  }
}
document.addEventListener("pointermove", revealTools);
document.addEventListener("pointerdown", revealTools);
document.addEventListener("keydown", revealTools);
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
  revealTools();
  if (expanded) expand.focus();
};

document.addEventListener("keydown", (event) => {
  if (
    event.altKey ||
    event.ctrlKey ||
    event.metaKey ||
    event.target instanceof HTMLInputElement ||
    document.querySelector("dialog[open], :popover-open")
  )
    return;
  if (event.key === "Escape" && document.body.classList.contains("expanded"))
    expand.click();
  if (event.key === "ArrowRight" && !jump.disabled) {
    event.preventDefault();
    jump.click();
  }
  if (event.key === "f" && !event.repeat) expand.click();
  if (event.key === "/" && !document.body.classList.contains("expanded")) {
    event.preventDefault();
    panel.showPopover();
    search.focus();
  }
});

const params = new URLSearchParams(location.search);
const initial = initialEntry(params);
if (initial) {
  browse(initial.source);
  select(initial);
} else if (params.has("animation") || params.has("submission")) {
  browse("repo");
  title.textContent = "Select an animation";
  error.textContent =
    "This animation link is unavailable. Choose another animation from the library.";
} else browse("local");
