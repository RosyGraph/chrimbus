import "./minimal";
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

const canvas = document.querySelector<HTMLCanvasElement>("#display")!;
const ctx = canvas.getContext("2d")!;
const title = document.querySelector<HTMLElement>("#playing")!;
const error = document.querySelector<HTMLElement>("#error")!;
const toggle = document.querySelector<HTMLButtonElement>("#toggle")!;
const frame = document.querySelector<HTMLInputElement>("#frame")!;
const clock = document.querySelector<HTMLElement>("#clock")!;
const fpsInput = document.querySelector<HTMLInputElement>("#fps")!;
const resetFps = document.querySelector<HTMLButtonElement>("#reset-fps")!;
const expand = document.querySelector<HTMLButtonElement>("#expand")!;
const glow = document.querySelector<HTMLButtonElement>("#glow")!;
function setExpanded(expanded: boolean) {
  document.body.classList.toggle("expanded", expanded);
  expand.setAttribute("aria-pressed", String(expanded));
  expand.title = expanded ? "Collapse" : "Expand";
  expand.setAttribute("aria-label", expand.title);
}
expand.onclick = () =>
  setExpanded(expand.getAttribute("aria-pressed") !== "true");
document.addEventListener("keydown", (event) => {
  if (
    event.key === "Escape" &&
    !document.querySelector("dialog[open]") &&
    document.body.classList.contains("expanded")
  ) {
    setExpanded(false);
    expand.focus();
  }
});
const search = document.querySelector<HTMLInputElement>("#search")!;
const list = document.querySelector<HTMLElement>("#examples")!;
const notice = document.querySelector<HTMLElement>("#notice")!;
const more = document.querySelector<HTMLButtonElement>("#more")!;
const upload = document.querySelector<HTMLInputElement>("#animation-upload")!;
const sources = {
  repo: document.querySelector<HTMLButtonElement>("#repo")!,
  local: document.querySelector<HTMLButtonElement>("#local")!,
  shared: document.querySelector<HTMLButtonElement>("#shared")!,
};
type Source = Entry["source"];
const library: Record<Source, Entry[]> = {
  repo: examples,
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
    title.textContent = entry.name;
    frame.max = String(frames.length - 1);
    frame.disabled = toggle.disabled = false;
    let index = 0;
    let playbackFps = fps;
    fpsInput.value = String(fps);
    fpsInput.disabled = glow.disabled = false;
    resetFps.disabled = true;
    function draw() {
      drawFrame(
        ctx,
        frames[index],
        map,
        glow.getAttribute("aria-pressed") === "true",
      );
      frame.value = String(index);
      clock.textContent = `${time(index / playbackFps)} / ${time(frames.length / playbackFps)}`;
    }
    let paused = false;
    function resume() {
      paused = false;
      toggle.textContent = "Pause";
      toggle.classList.remove("paused");
      stop = play(playbackFps, () => {
        index = (index + 1) % frames.length;
        draw();
      });
    }
    function pause() {
      paused = true;
      stop();
      toggle.textContent = "Play";
      toggle.classList.add("paused");
    }
    function setFps(next: number) {
      fpsInput.value = String(next);
      resetFps.disabled = next === fps;
      if (next === playbackFps) return;
      playbackFps = next;
      if (!paused) {
        stop();
        resume();
      }
      draw();
    }
    fpsInput.oninput = () => {
      if (fpsInput.validity.valid) setFps(fpsInput.valueAsNumber);
    };
    fpsInput.onchange = () => {
      fpsInput.value = String(playbackFps);
    };
    resetFps.onclick = () => setFps(fps);
    glow.onclick = () => {
      glow.setAttribute(
        "aria-pressed",
        String(glow.getAttribute("aria-pressed") !== "true"),
      );
      draw();
    };
    toggle.onclick = () => (paused ? resume() : pause());
    frame.oninput = () => {
      index = frame.valueAsNumber;
      draw();
    };
    draw();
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

function matchesQuery(name: string, query: string) {
  const normalize = (s: string) => s.toLowerCase().replace(/[-_ ]+/g, " ");
  return normalize(name).includes(normalize(query));
}

function renderList() {
  const entries = library[source];
  const query = search.value.trim();
  const matches = entries.filter((entry) => matchesQuery(entry.name, query));
  const shared = source === "shared";
  more.hidden = !shared || !before;
  more.disabled = !!pageRequest;
  if (shared && pageRequest) notice.textContent = "Loading submissions…";
  else if (shared && pageError) notice.textContent = pageError;
  else if (shared && !entries.length)
    notice.textContent = "No submissions yet.";
  else if (source === "local" && !entries.length) {
    notice.textContent = "Open one or more JSON files to preview them here.";
  } else {
    notice.textContent = `${matches.length} of ${entries.length} ${shared && before ? "loaded " : ""}animations`;
  }
  buttons.clear();
  for (const entry of matches) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "file-button";
    button.append(entry.name, document.createElement("small"));
    button.onclick = () => select(entry);
    buttons.set(entry, button);
  }
  list.replaceChildren(...buttons.values());
  updateSelection();
}

// Keep the focused button in place when a download finishes.
function updateSelection() {
  for (const [entry, button] of buttons) {
    const selected =
      entry === current ||
      (entry.source === "shared" &&
        current?.source === "shared" &&
        entry.id === current.id);
    button.setAttribute("aria-pressed", String(selected));
    button.lastElementChild!.textContent =
      entry === pending ? "Loading…" : (entry.status ?? "");
  }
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
  for (const button of Object.values(sources)) {
    button.setAttribute("aria-pressed", String(button === sources[next]));
  }
  search.value = "";
  list.scrollTop = 0;
  if (next === "shared") loadPage();
  else renderList();
}

sources.shared.hidden = !galleryURL;
sources.repo.onclick = () => browse("repo");
sources.local.onclick = () => browse("local");
sources.shared.onclick = () => browse("shared");
more.onclick = () => loadPage(before);
search.oninput = renderList;
document.querySelector<HTMLButtonElement>("#open")!.onclick = () =>
  upload.click();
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

const params = new URLSearchParams(location.search);
const initial = initialEntry(params);
if (initial) {
  browse(initial.source);
  // Show the linked file in the list without scrolling the whole page on phones.
  const selected = buttons.get(initial);
  if (selected) {
    const rows = Math.floor(list.clientHeight / selected.offsetHeight);
    list.scrollTop =
      selected.offsetTop - Math.floor(rows / 2) * selected.offsetHeight;
  }
  select(initial);
} else if (params.has("animation") || params.has("submission")) {
  browse("repo");
  title.textContent = "Select an animation";
  error.textContent =
    "This animation link is unavailable. Choose another animation from the library.";
} else browse("local");
