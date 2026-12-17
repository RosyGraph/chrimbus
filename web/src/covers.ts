import examples from "./example-icons.json";
import { titleFor } from "./labels";
import type { Entry } from "./library";

// The order matches the 20px cells in covers.webp. Save names, not offsets.
const tiles: [name: string, tint: string, match?: RegExp][] = [
  ["Snowflake", "ice", /twinkl|frost/],
  ["Candy cane", "rose", /candy/],
  ["Pine tree", "pine", /tree|forest/],
  ["Rainbow", "violet", /rainbow/],
  ["Star", "gold", /star/],
  ["Snowman", "ice", /snowman/],
  ["Heart", "rose", /heart|love/],
  ["Matrix", "pine", /matrix/],
  ["Moon", "violet", /magi|white|moon|night/],
  ["Fireworks", "rose", /nye|random|carnival|firework/],
  ["Gift", "pine", /gift|chrimbus/],
  ["Gamepad", "violet", /game/],
  ["Pixels", "violet"],
  ["Triangle", "violet", /rule|ca$|triangle/],
  ["Meteor", "violet", /meteor|comet/],
  ["Orbit", "violet", /circle|dvd|pinwheel|radial/],
  ["Wave", "ice", /chase|wave/],
  ["Stripes", "pine", /brazil|mexico|stripe/],
  ["Snake", "pine", /snake/],
  ["Ornament", "rose", /red|strobe|ornament/],
  ["File", "ice"],
  ["Equalizer", "pine", /music|sound/],
  ["Snowdrift", "ice", /snow/],
  ["Gradient", "rose", /gradient/],
];
const defaults = new Map(Object.entries(examples));
const dialog = document.querySelector<HTMLDialogElement>("#picker")!;
const choices = dialog.querySelector<HTMLElement>(".choices")!;
const reset = dialog.querySelector<HTMLButtonElement>("#reset-icon")!;
const overrides = new Map<string | Entry, string | null>();

function defaultTile(entry: Entry) {
  if (entry.source === "shared") return "Equalizer";
  if (entry.source === "repo" && defaults.has(entry.name))
    return defaults.get(entry.name);
  const name = entry.name.toLowerCase().replace(/\.json$/, "");
  return (
    tiles.find(([, , match]) => match?.test(name))?.[0] ??
    (entry.source === "local" ? "File" : "Pixels")
  );
}

function preferenceKey(entry: Entry) {
  if (entry.source === "local") return entry;
  const id = entry.source === "shared" ? entry.id : entry.name;
  return `chrimbus.icon.${entry.source}.${id}`;
}

function selectedTile(entry: Entry) {
  const key = preferenceKey(entry);
  if (typeof key === "string" && !overrides.has(key)) {
    try {
      overrides.set(key, localStorage.getItem(key));
    } catch {
      overrides.set(key, null);
    }
  }
  const saved = overrides.get(key);
  const automatic = defaultTile(entry);
  return (
    tiles.find((tile) => tile[0] === saved) ??
    tiles.find((tile) => tile[0] === automatic) ??
    tiles[0]
  );
}

function paint(control: HTMLButtonElement, tile: (typeof tiles)[number]) {
  control.className = "cover " + tile[1];
  control.style.setProperty("--tile", String(tiles.indexOf(tile)));
}

export function bindCover(
  control: HTMLButtonElement,
  entry: Entry,
  refresh: () => void,
) {
  const tile = selectedTile(entry);
  paint(control, tile);
  control.setAttribute("aria-label", `Choose icon for ${titleFor(entry)}`);
  control.title = "Choose icon";
  control.setAttribute("aria-haspopup", "dialog");
  control.onclick = () => {
    const key = preferenceKey(entry);
    const choose = (name: string | null) => {
      overrides.set(key, name);
      // Local files never write their names or icon choices to storage.
      if (typeof key === "string") {
        try {
          if (name === null) localStorage.removeItem(key);
          else localStorage.setItem(key, name);
        } catch {
          // Keep the choice for the current tab when storage is blocked.
        }
      }
      dialog.close();
      refresh();
    };
    dialog.querySelector("#icon-target")!.textContent = titleFor(entry);
    dialog.querySelector("#icon-scope")!.textContent =
      entry.source === "local"
        ? "For this tab only"
        : "Personal to this browser";
    choices.replaceChildren(
      ...tiles.map((option) => {
        const button = document.createElement("button");
        button.type = "button";
        paint(button, option);
        button.ariaPressed = String(tile === option);
        button.title = option[0];
        button.setAttribute("aria-label", option[0]);
        button.autofocus = tile === option;
        button.onclick = () => choose(option[0]);
        return button;
      }),
    );
    reset.onclick = () => choose(null);
    dialog.showModal();
  };
}

dialog.onclick = (event) => {
  if (event.target === dialog) dialog.close();
};
